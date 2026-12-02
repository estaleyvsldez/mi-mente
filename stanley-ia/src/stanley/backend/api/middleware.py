"""Middleware del backend.

Orden (de fuera hacia dentro): contexto de la petición → límite de peticiones → token de la API
(opcional) → **sesión y permisos** (Bloque 12) → **Output Validator** (Bloque 12) → tamaño.

* **Sesión:** toda ruta de ``/api`` (salvo las públicas) exige la cabecera ``X-Stanley-Session``
  con un token de sesión válido. La identidad sale de la sesión, no de lo que diga el cliente.
* **Permisos:** cada ruta tiene un módulo y un nivel (READ/WRITE/EXECUTE/ADMIN,
  :func:`stanley.security.route_permission`); sin el nivel → 403. Todo se aplica en el backend.
* **Output Validator:** ninguna respuesta JSON sale con un secreto conocido o con forma de clave.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from sqlalchemy.exc import OperationalError
from starlette.concurrency import run_in_threadpool

from stanley.backend.api.errors import error_response
from stanley.kernel import AuditLog
from stanley.security import SecurityEngine, route_permission

SESSION_HEADER = "x-stanley-session"
API_PREFIX = "/api/v1"
# Rutas de la API que no exigen sesión: estado, documentación y el propio inicio de sesión
SESSION_EXEMPT = frozenset(
    {
        "/api",
        "/api/docs",
        "/api/openapi.json",
        "/api/docs/oauth2-redirect",
        "/api/v1/health",
        "/api/v1/auth/status",
        "/api/v1/auth/login",
        "/api/v1/auth/bootstrap",
    }
)

Next = Callable[[Request], Awaitable[Response]]
access_log = logging.getLogger("stanley.backend.access")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
# La página de la interfaz y sus archivos estáticos no contienen datos: los datos se piden a la
# API, que sí exige el token cuando está configurado.
PUBLIC_PATHS = frozenset(
    {
        "/api",
        "/api/v1/health",
        "/memoria",
        "/misiones",
        "/ui/memoria.js",
        "/ui/memoria.css",
        "/ui/misiones.js",
        "/ui/misiones.css",
        "/ordenador",
        "/ui/ordenador.js",
        "/ui/ordenador.css",
        "/acceso",
        "/seguridad",
        "/ui/sesion.js",
        "/ui/acceso.js",
        "/ui/seguridad.js",
        "/ui/seguridad.css",
        "/desarrollo",
        "/ui/desarrollo.js",
        "/ui/desarrollo.css",
        "/quant",
        "/ui/quant.js",
        "/ui/quant.css",
        "/media",
        "/ui/media.js",
        "/ui/media.css",
        "/api/v1/auth/status",
    }
)
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def _client(request: Request) -> str:
    return request.client.host if request.client else "desconocido"


def install_middleware(
    app: FastAPI,
    *,
    rate_limit_per_minute: int,
    max_body_bytes: int,
    api_token: str | None,
    audit: AuditLog,
    security: SecurityEngine | None = None,
) -> None:
    # Cada registro envuelve al anterior: el último añadido es el más externo.
    _add_body_size_limit(app, max_body_bytes)
    if security is not None:
        _add_output_validator(app, security)
        _add_session_auth(app, security)
    if api_token is not None:
        _add_token_auth(app, api_token, audit)
    _add_rate_limit(app, rate_limit_per_minute)
    _add_request_context(app)


def _add_body_size_limit(app: FastAPI, max_body_bytes: int) -> None:
    @app.middleware("http")
    async def body_size_limit(request: Request, call_next: Next) -> Response:
        if request.method not in {"POST", "PUT", "PATCH"}:
            return await call_next(request)
        length = request.headers.get("content-length")
        if length is None and "chunked" in request.headers.get("transfer-encoding", ""):
            return error_response(request, 411, "length_required", "Se requiere Content-Length")
        if length is not None and (not length.isdigit() or int(length) > max_body_bytes):
            details = {"max_bytes": max_body_bytes}
            return error_response(
                request, 413, "payload_too_large", "Cuerpo demasiado grande", details
            )
        return await call_next(request)


def _add_token_auth(app: FastAPI, api_token: str, audit: AuditLog) -> None:
    expected = api_token.encode()

    @app.middleware("http")
    async def token_auth(request: Request, call_next: Next) -> Response:
        if request.url.path in PUBLIC_PATHS or request.method == "OPTIONS":
            return await call_next(request)
        header = request.headers.get("authorization", "")
        supplied = header.removeprefix("Bearer ").strip() if header.startswith("Bearer ") else ""
        if hmac.compare_digest(supplied.encode(), expected):
            return await call_next(request)
        audit.append(
            "backend.auth_failed", "api", {"path": request.url.path, "client": _client(request)}
        )
        return error_response(
            request,
            401,
            "unauthorized",
            "Token ausente o inválido",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _add_session_auth(app: FastAPI, security: SecurityEngine) -> None:
    @app.middleware("http")
    async def session_auth(request: Request, call_next: Next) -> Response:
        path = request.url.path
        if not path.startswith("/api") or path in SESSION_EXEMPT or request.method == "OPTIONS":
            return await call_next(request)
        token = request.headers.get(SESSION_HEADER, "").strip()
        try:
            identity = await run_in_threadpool(security.auth.authenticate, token) if token else None
        except OperationalError:  # sin BD no se puede comprobar la sesión: se cierra el paso
            access_log.exception("No se pudo comprobar la sesión")
            return error_response(
                request, 503, "database_unavailable", "La base de datos no está disponible"
            )
        request_id = getattr(request.state, "request_id", "") or ""
        if identity is None:
            configured = not await run_in_threadpool(security.auth.needs_bootstrap)
            await run_in_threadpool(
                security.audit.record,
                "access_denied",
                "anónimo",
                result="denied",
                operation=f"{request.method} {path}"[:200],
                severity="low" if not token else "medium",
                details={"reason": "invalid_session" if token else "no_session"},
                client=_client(request),
                request_id=request_id,
            )
            code, message = (
                ("unauthenticated", "Inicia sesión: falta una sesión válida")
                if configured
                else ("setup_required", "Configura primero la cuenta del propietario (/acceso)")
            )
            return error_response(request, 401, code, message)
        relative = path.removeprefix(API_PREFIX) or "/"
        module, needed = route_permission(request.method, relative)
        if not identity.can(module, needed):
            await run_in_threadpool(
                security.audit.record,
                "access_denied",
                identity.actor,
                result="denied",
                module=module,
                operation=f"{request.method} {path}"[:200],
                permission=needed.name,
                severity="medium",
                details={"reason": "forbidden", "role": identity.role},
                client=_client(request),
                request_id=request_id,
            )
            return error_response(
                request,
                403,
                "forbidden",
                f"Sin permiso {needed.name} en el módulo {module}",
                {"module": module, "required": needed.name},
            )
        request.state.identity = identity
        request.state.permission = (module, needed)
        return await call_next(request)


def _redact_strings(value: Any, redact: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_redact_strings(v, redact) for v in value]
    if isinstance(value, dict):
        return {k: _redact_strings(v, redact) for k, v in value.items()}
    return value


def _add_output_validator(app: FastAPI, security: SecurityEngine) -> None:
    redact = security.secrets.redact

    @app.middleware("http")
    async def output_validator(request: Request, call_next: Next) -> Response:
        response = await call_next(request)
        content_type = response.headers.get("content-type", "")
        if not request.url.path.startswith("/api") or "application/json" not in content_type:
            return response
        body = b"".join([chunk async for chunk in response.body_iterator])  # type: ignore[attr-defined]
        try:
            payload = json.loads(body)
        except ValueError:
            payload = None
        if payload is not None:
            clean = _redact_strings(payload, redact)
            if clean != payload:
                body = json.dumps(clean, ensure_ascii=False).encode()
                identity = getattr(request.state, "identity", None)
                await run_in_threadpool(
                    security.audit.record,
                    "secret_redacted",
                    identity.actor if identity else "anónimo",
                    result="redacted",
                    operation=f"{request.method} {request.url.path}"[:200],
                    severity="high",
                    details={"reason": "La respuesta contenía un secreto: se ocultó"},
                    client=_client(request),
                )
        headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
        return Response(body, status_code=response.status_code, headers=headers)


def _add_rate_limit(app: FastAPI, per_minute: int) -> None:
    limiter = _RateLimiter(per_minute)

    @app.middleware("http")
    async def rate_limit(request: Request, call_next: Next) -> Response:
        if request.url.path in PUBLIC_PATHS:
            return await call_next(request)
        retry_after = limiter.hit(_client(request))
        if retry_after is None:
            return await call_next(request)
        details = {"limit_per_minute": per_minute}
        headers = {"Retry-After": str(retry_after)}
        return error_response(
            request, 429, "rate_limited", "Demasiadas peticiones", details, headers
        )


def _add_request_context(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next: Next) -> Response:
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if _REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        access_log.info(
            "%s %s %s %.1fms request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            request_id,
        )
        return response


class _RateLimiter:
    """Ventana deslizante de 60 s por cliente, en memoria (un único proceso)."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, client: str) -> int | None:
        now = time.monotonic()
        with self._lock:
            window = self._hits[client]
            while window and now - window[0] >= 60:
                window.popleft()
            if len(window) >= self.per_minute:
                return max(1, int(60 - (now - window[0])) + 1)
            window.append(now)
        return None
