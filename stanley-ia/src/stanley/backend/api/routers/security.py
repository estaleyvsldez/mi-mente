"""Security Engine (``/api/v1/security``): monitor, auditoría, sesiones, permisos, cuentas de
servicio y análisis de amenazas. Todo exige ADMIN salvo ``status`` y ``scan`` (READ)."""

from __future__ import annotations

import secrets as pysecrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from pydantic import Field
from sqlalchemy import select

from stanley.backend.api.deps import State
from stanley.backend.api.responses import ok
from stanley.backend.api.routers.auth import security_engine
from stanley.backend.db.models import User, UserRole
from stanley.backend.errors import DomainValidationError, NotFoundError
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.security import AuthError
from stanley.security.auth import hash_password
from stanley.security.permissions import MODULES

router = APIRouter(prefix="/security", tags=["seguridad"])
LevelName = Literal["NONE", "READ", "WRITE", "EXECUTE", "ADMIN"]


class PermissionGrant(InputModel):
    module: str = Field(min_length=1, max_length=40)
    level: LevelName


class PasswordSet(InputModel):
    password: str = Field(min_length=1, max_length=256)


class ServiceAccount(InputModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-z0-9_.-]+$")
    display_name: str | None = Field(default=None, max_length=100)


class ScanRequest(InputModel):
    text: str = Field(min_length=1, max_length=100_000)
    kind: Literal["text", "command", "path", "sql"] = "text"


def _auth_call(function: Any, *args: Any) -> Any:
    try:
        return function(*args)
    except AuthError as exc:
        if exc.code == "not_found":
            raise NotFoundError(str(exc)) from exc
        raise DomainValidationError(str(exc)) from exc


def _actor(request: Request) -> str:
    actor: str = request.state.identity.actor
    return actor


@router.get("/status", summary="Security Monitor: estado y actividad de 24 h")
def status(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, security_engine(state).status())


@router.get("/events", summary="Auditoría de seguridad (sin secretos)")
def events(
    request: Request,
    state: State,
    event: Annotated[str | None, Query(max_length=40)] = None,
    actor: Annotated[str | None, Query(max_length=100)] = None,
    severity: Annotated[str | None, Query(max_length=10)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> ApiResponse[list[dict[str, Any]]]:
    sec = security_engine(state)
    return ok(
        request,
        sec.audit.events(event=event, actor=actor, severity=severity, limit=limit, offset=offset),
    )


@router.get("/sessions", summary="Sesiones activas")
def sessions(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, security_engine(state).auth.active_sessions())


@router.post("/sessions/{session_id}/revoke", summary="Cerrar una sesión")
def revoke_session(session_id: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    revoked = sec.auth.revoke_session(session_id, "revoked_by_admin")
    if not revoked:
        raise NotFoundError("Sesión no encontrada o ya cerrada")
    sec.audit.record(
        "session_revoked",
        _actor(request),
        result="ok",
        module="security",
        permission="ADMIN",
        details={"session": session_id},
    )
    return ok(request, {"revoked": True})


@router.get("/users", summary="Usuarios con su rol, bloqueo y permisos efectivos")
def users(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    sec = security_engine(state)
    with state.db.transaction() as session:
        ids = session.scalars(
            select(User.id).where(User.deleted_at.is_(None)).order_by(User.username)
        ).all()
    result = []
    for user_id in ids:
        data = sec.auth.permissions(user_id)
        with state.db.transaction() as session:
            user = session.get(User, user_id)
            assert user is not None  # noqa: S101
            data.update(
                {
                    "has_password": user.password_hash is not None,
                    "is_active": user.is_active,
                    "is_service": user.is_service,
                    "locked_until": user.locked_until.isoformat() if user.locked_until else None,
                    "last_login_at": (
                        user.last_login_at.isoformat() if user.last_login_at else None
                    ),
                }
            )
        result.append(data)
    return ok(request, result)


@router.put("/users/{user_id}/permissions", summary="Conceder un nivel en un módulo")
def grant(
    user_id: str, body: PermissionGrant, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    if body.module not in MODULES:
        raise DomainValidationError(f"Módulo desconocido: {body.module}")
    if user_id == request.state.identity.user_id and body.module == "security":
        raise DomainValidationError("No puedes cambiar tu propio permiso de seguridad")
    result = _auth_call(
        lambda: sec.auth.grant(user_id, body.module, body.level, by=_actor(request))
    )
    sec.audit.record(
        "permission_change",
        _actor(request),
        result="ok",
        module=body.module,
        permission="ADMIN",
        severity="medium",
        details={"user_id": user_id, "level": body.level},
    )
    return ok(request, result)


@router.delete("/users/{user_id}/permissions/{module}", summary="Volver al nivel del rol")
def reset(user_id: str, module: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    result = _auth_call(sec.auth.reset_permission, user_id, module)
    sec.audit.record(
        "permission_change",
        _actor(request),
        result="ok",
        module=module,
        permission="ADMIN",
        details={"user_id": user_id, "level": "rol"},
    )
    return ok(request, result)


@router.post("/users/{user_id}/password", summary="Establecer la contraseña de un usuario")
def set_password(
    user_id: str, body: PasswordSet, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    _auth_call(sec.auth.set_password, user_id, body.password)
    sec.audit.record(
        "password_set",
        _actor(request),
        result="ok",
        module="security",
        permission="ADMIN",
        severity="medium",
        details={"user_id": user_id},
    )
    return ok(request, {"user_id": user_id, "password_set": True, "sessions_revoked": True})


@router.post("/users/{user_id}/unlock", summary="Desbloquear una cuenta")
def unlock(user_id: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    sec = security_engine(state)
    sec.auth.unlock(user_id)
    sec.audit.record(
        "account_unlocked",
        _actor(request),
        result="ok",
        module="security",
        permission="ADMIN",
        details={"user_id": user_id},
    )
    return ok(request, {"user_id": user_id, "unlocked": True})


@router.post("/service-accounts", status_code=201, summary="Crear una cuenta de servicio (IA)")
def service_account(
    body: ServiceAccount, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    """Para procesos de IA con sesión propia: leen y escriben, **nunca** ejecutan, aprueban ni
    administran. La contraseña se muestra una sola vez."""
    sec = security_engine(state)
    password = pysecrets.token_urlsafe(24)
    with state.db.transaction() as session:
        if session.scalar(select(User.id).where(User.username == body.username)):
            raise DomainValidationError("Ese nombre de usuario ya existe")
        user = User(
            username=body.username,
            display_name=body.display_name or body.username,
            role=UserRole.VIEWER,
            is_service=True,
            password_hash=hash_password(password, n=sec.auth.policy.scrypt_n),
        )
        session.add(user)
        session.flush()
        user_id = user.id
    sec.audit.record(
        "service_account",
        _actor(request),
        result="ok",
        module="security",
        permission="ADMIN",
        severity="medium",
        details={"user_id": user_id, "username": body.username},
    )
    return ok(
        request,
        {
            "user_id": user_id,
            "username": body.username,
            "actor": f"service:{body.username}",
            "password": password,
            "note": "Se muestra una sola vez",
        },
    )


@router.post("/scan", summary="Analizar un texto, comando, ruta o SQL con el Threat Detector")
def scan(body: ScanRequest, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    detector = security_engine(state).detector
    report = {
        "text": detector.scan_text,
        "command": detector.scan_command,
        "path": detector.scan_path,
        "sql": detector.scan_sql,
    }[body.kind](body.text)
    return ok(request, report.as_dict())
