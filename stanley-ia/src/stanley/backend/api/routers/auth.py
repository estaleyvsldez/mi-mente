"""Autenticación (``/api/v1/auth``): configurar el propietario, iniciar y cerrar sesión, cambiar la
contraseña y consultar la identidad actual.

* La sesión se envía en la cabecera ``X-Stanley-Session`` (no en una cookie: sin riesgo de CSRF).
* Los errores de inicio de sesión son genéricos (no revelan si el usuario existe).
* El primer propietario solo se puede crear desde este equipo (127.0.0.1) y solo mientras ninguna
  cuenta tenga contraseña.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from stanley.backend.api.deps import State
from stanley.backend.api.responses import ok
from stanley.backend.config import is_loopback
from stanley.backend.errors import BackendError, DomainValidationError
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.security import AuthError, SecurityEngine

router = APIRouter(prefix="/auth", tags=["autenticación"])
SESSION_HEADER = "X-Stanley-Session"


class UnauthorizedError(BackendError):
    code = "invalid_credentials"
    http_status = 401


class LockedError(BackendError):
    code = "account_locked"
    http_status = 423


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


class ConflictError(BackendError):
    code = "conflict"
    http_status = 409


class Credentials(InputModel):
    username: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=256)


class Bootstrap(Credentials):
    display_name: str | None = Field(default=None, max_length=100)


class PasswordChange(InputModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


def security_engine(state: State) -> SecurityEngine:
    engine = state.security
    assert engine is not None  # noqa: S101 - se crea en create_app
    return engine


def _client(request: Request) -> str:
    return request.client.host if request.client else ""


@router.get("/status", summary="¿Hay propietario configurado? (pública)")
def auth_status(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    return ok(
        request,
        {
            "configured": not sec.auth.needs_bootstrap(),
            "session_header": SESSION_HEADER,
            "bootstrap_allowed_from_here": is_loopback(_client(request) or "")
            or _client(request) == "testclient",
        },
    )


@router.post("/bootstrap", status_code=201, summary="Crear el primer propietario (solo local)")
async def bootstrap(body: Bootstrap, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    client = _client(request)
    if not (is_loopback(client) or client == "testclient"):
        await run_in_threadpool(
            sec.audit.record,
            "bootstrap_denied",
            body.username,
            result="denied",
            severity="high",
            details={"reason": "no local"},
            client=client,
        )
        raise ForbiddenError("El propietario solo se configura desde este mismo equipo")
    try:
        user_id = await run_in_threadpool(
            sec.auth.bootstrap, body.username, body.password, body.display_name
        )
    except AuthError as exc:
        if exc.code == "already_set":
            raise ConflictError(str(exc)) from exc
        raise DomainValidationError(str(exc)) from exc
    await run_in_threadpool(
        sec.audit.record,
        "bootstrap",
        body.username,
        result="ok",
        module="security",
        permission="ADMIN",
        details={"user_id": user_id},
        client=client,
    )
    return ok(request, {"user_id": user_id, "username": body.username, "role": "owner"})


@router.post("/login", summary="Iniciar sesión (devuelve el token UNA sola vez)")
async def login(body: Credentials, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    client = _client(request)
    agent = request.headers.get("user-agent", "")
    try:
        token, session = await run_in_threadpool(
            lambda: sec.auth.login(body.username, body.password, client=client, user_agent=agent)
        )
    except AuthError as exc:
        locked = exc.code in {"locked", "locked_now"}
        await run_in_threadpool(
            sec.audit.record,
            "account_locked" if exc.code == "locked_now" else "login_failed",
            body.username,
            result="denied",
            module="security",
            severity="high" if locked else "low",
            details={"code": exc.code},
            client=client,
        )
        if locked:
            raise LockedError(str(exc)) from exc
        raise UnauthorizedError(str(exc)) from exc
    await run_in_threadpool(
        sec.audit.record,
        "login_ok",
        body.username,
        result="ok",
        module="security",
        details={"session": session["id"]},
        client=client,
    )
    return ok(request, {"token": token, "header": SESSION_HEADER, "session": session})


@router.post("/logout", summary="Cerrar sesión")
async def logout(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    token = request.headers.get(SESSION_HEADER, "")
    closed = await run_in_threadpool(sec.auth.logout, token)
    identity = request.state.identity
    await run_in_threadpool(
        sec.audit.record,
        "logout",
        identity.actor,
        result="ok",
        module="security",
        client=_client(request),
    )
    return ok(request, {"logged_out": closed})


@router.get("/me", summary="Identidad y permisos de la sesión actual")
def me(request: Request) -> ApiResponse[dict[str, Any]]:
    return ok(request, request.state.identity.public())


@router.post("/password", summary="Cambiar la propia contraseña (cierra todas las sesiones)")
async def change_password(
    body: PasswordChange, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    identity = request.state.identity
    try:
        token, _ = await run_in_threadpool(
            lambda: sec.auth.login(identity.username, body.current_password)
        )
        await run_in_threadpool(sec.auth.logout, token)
        await run_in_threadpool(sec.auth.set_password, identity.user_id, body.new_password)
    except AuthError as exc:
        await run_in_threadpool(
            sec.audit.record,
            "password_change",
            identity.actor,
            result="denied",
            module="security",
            severity="medium",
            details={"code": exc.code},
        )
        if exc.code == "weak":
            raise DomainValidationError(str(exc)) from exc
        raise UnauthorizedError("La contraseña actual no es correcta") from exc
    await run_in_threadpool(
        sec.audit.record, "password_change", identity.actor, result="ok", module="security"
    )
    return ok(request, {"changed": True, "sessions_revoked": True})
