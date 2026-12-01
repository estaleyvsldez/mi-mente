"""Middleware del backend.

Orden (de fuera hacia dentro): contexto de la petición → límite de peticiones → token → tamaño.
"""

from __future__ import annotations

import hmac
import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from stanley.backend.api.errors import error_response
from stanley.kernel import AuditLog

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
) -> None:
    # Cada registro envuelve al anterior: el último añadido es el más externo.
    _add_body_size_limit(app, max_body_bytes)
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
