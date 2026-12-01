"""Authentication Manager: contraseñas, sesiones, bloqueo por intentos y cierre de sesión.

* **Contraseñas:** solo se guarda un *hash* scrypt (``hashlib.scrypt``, sal aleatoria de 16 bytes,
  N=2^15, r=8, p=1). Nunca texto plano. Se comparan en tiempo constante.
* **Política:** al menos 12 caracteres, no igual al usuario y no de la lista de contraseñas
  comunes.
* **Sesiones:** token aleatorio de 256 bits que se entrega **una vez**; la base de datos guarda
  solo su SHA-256. Caducan por tiempo absoluto (12 h por defecto) y por inactividad (60 min).
  Cerrar sesión, cambiar la contraseña o desactivar el usuario las revoca.
* **Intentos repetidos:** tras 5 fallos seguidos la cuenta se bloquea 15 minutos. El mensaje de
  error es siempre el mismo (no revela si el usuario existe) y se hace el mismo trabajo de
  cálculo exista o no.
* **Primer propietario:** :meth:`AuthManager.bootstrap` solo funciona mientras ninguna cuenta
  tenga contraseña.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from stanley.backend.db import Database
from stanley.backend.db.base import utcnow
from stanley.backend.db.models import AuthSession, User, UserPermission, UserRole
from stanley.security.permissions import MODULES, Level, effective_levels

SCRYPT_N = 2**15
MIN_SCRYPT_N = 2**14
SCRYPT_R, SCRYPT_P = 8, 1
MIN_PASSWORD = 12
MAX_PASSWORD = 256
COMMON = frozenset(
    {
        "123456789012",
        "contraseña123",
        "password1234",
        "qwertyuiopas",
        "administrador",
        "stanleystanley",
        "000000000000",
        "111111111111",
        "passwordpassword",
    }
)
GENERIC_LOGIN_ERROR = "Usuario o contraseña incorrectos"


class AuthError(Exception):
    """Error de autenticación. ``code`` es estable para la API."""

    def __init__(self, message: str, code: str = "invalid_credentials") -> None:
        super().__init__(message)
        self.code = code


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def hash_password(password: str, *, n: int = SCRYPT_N) -> str:
    if n < MIN_SCRYPT_N:
        raise ValueError("Parámetro scrypt demasiado débil")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode(), salt=salt, n=n, r=SCRYPT_R, p=SCRYPT_P, maxmem=128 * 1024 * 1024
    )
    return f"scrypt${n}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=128 * 1024 * 1024,
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def check_password_policy(password: str, username: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AuthError(f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres", "weak")
    if len(password) > MAX_PASSWORD:
        raise AuthError("La contraseña es demasiado larga", "weak")
    lowered = password.lower()
    if lowered == username.lower() or lowered in COMMON or len(set(password)) < 4:
        raise AuthError("La contraseña es demasiado fácil de adivinar", "weak")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Identity:
    """Quién hace la petición, derivado de una sesión válida (nunca de una cabecera libre)."""

    user_id: str
    username: str
    role: str
    is_service: bool
    session_id: str
    levels: dict[str, Level]

    @property
    def actor(self) -> str:
        return f"service:{self.username}" if self.is_service else self.username

    def can(self, module: str, level: Level) -> bool:
        return self.levels.get(module, Level.NONE) >= level

    def public(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "actor": self.actor,
            "role": self.role,
            "is_service": self.is_service,
            "permissions": {m: lvl.name for m, lvl in sorted(self.levels.items())},
        }


@dataclass(frozen=True)
class AuthPolicy:
    session_hours: float = 12.0
    idle_minutes: float = 60.0
    max_failed: int = 5
    lockout_minutes: float = 15.0
    scrypt_n: int = SCRYPT_N


class AuthManager:
    def __init__(self, db: Database, policy: AuthPolicy | None = None) -> None:
        self.db = db
        self.policy = policy or AuthPolicy()
        # Hash de referencia: se verifica contra él cuando el usuario no existe (mismo coste)
        self._dummy = hash_password(secrets.token_hex(16), n=self.policy.scrypt_n)

    # --- cuentas --------------------------------------------------------------------------
    def needs_bootstrap(self) -> bool:
        with self.db.transaction() as session:
            has = session.scalar(
                select(User.id).where(User.password_hash.is_not(None), User.deleted_at.is_(None))
            )
            return has is None

    def bootstrap(self, username: str, password: str, display_name: str | None = None) -> str:
        """Crea (o activa) el primer propietario. Solo mientras nadie tenga contraseña."""
        check_password_policy(password, username)
        hashed = hash_password(password, n=self.policy.scrypt_n)
        with self.db.transaction() as session:
            if session.scalar(select(User.id).where(User.password_hash.is_not(None))):
                raise AuthError("El sistema ya tiene un propietario configurado", "already_set")
            user = session.scalar(select(User).where(User.username == username))
            if user is None:
                user = User(username=username, display_name=display_name or username)
                session.add(user)
            user.role = UserRole.OWNER
            user.is_active = True
            user.is_service = False
            user.password_hash = hashed
            user.password_changed_at = utcnow()
            session.flush()
            return user.id

    def set_password(self, user_id: str, password: str) -> None:
        with self.db.transaction() as session:
            user = session.get(User, user_id)
            if user is None or user.deleted_at is not None:
                raise AuthError("Usuario no encontrado", "not_found")
            check_password_policy(password, user.username)
            user.password_hash = hash_password(password, n=self.policy.scrypt_n)
            user.password_changed_at = utcnow()
            user.failed_logins = 0
            user.locked_until = None
            self._revoke_user(session, user_id, "password_changed")

    def unlock(self, user_id: str) -> None:
        with self.db.transaction() as session:
            user = session.get(User, user_id)
            if user is not None:
                user.failed_logins = 0
                user.locked_until = None

    # --- sesiones -------------------------------------------------------------------------
    def login(
        self, username: str, password: str, *, client: str = "", user_agent: str = ""
    ) -> tuple[str, dict[str, Any]]:
        now = utcnow()
        failure: AuthError | None = None
        # El fallo se decide DENTRO de la transacción pero se lanza FUERA: así el contador de
        # intentos y el bloqueo se guardan (lanzar dentro desharía la transacción).
        with self.db.transaction() as session:
            user = session.scalar(
                select(User).where(User.username == username, User.deleted_at.is_(None))
            )
            if user is None or not user.password_hash:
                verify_password(password, self._dummy)  # mismo coste: no revela si existe
                failure = AuthError(GENERIC_LOGIN_ERROR)
            elif user.locked_until is not None and user.locked_until > now:
                verify_password(password, self._dummy)
                failure = AuthError(
                    "Cuenta bloqueada temporalmente por intentos fallidos", "locked"
                )
            elif not verify_password(password, user.password_hash) or not user.is_active:
                user.failed_logins += 1
                if user.failed_logins >= self.policy.max_failed:
                    user.locked_until = now + timedelta(minutes=self.policy.lockout_minutes)
                    user.failed_logins = 0
                    failure = AuthError(
                        "Cuenta bloqueada temporalmente por intentos fallidos", "locked_now"
                    )
                else:
                    failure = AuthError(GENERIC_LOGIN_ERROR)
            else:
                user.failed_logins = 0
                user.locked_until = None
                user.last_login_at = now
                token = secrets.token_urlsafe(32)
                row = AuthSession(
                    user_id=user.id,
                    token_hash=token_hash(token),
                    expires_at=now + timedelta(hours=self.policy.session_hours),
                    last_seen_at=now,
                    client=client[:100],
                    user_agent=user_agent[:200],
                )
                session.add(row)
                session.flush()
                view = self._session_view(row, user)
        if failure is not None:
            raise failure
        return token, view

    def authenticate(self, token: str) -> Identity | None:
        if not token or len(token) > 200:
            return None
        now = utcnow()
        with self.db.transaction() as session:
            row = session.scalar(
                select(AuthSession).where(AuthSession.token_hash == token_hash(token))
            )
            if row is None or row.revoked_at is not None:
                return None
            user = session.get(User, row.user_id)
            idle_limit = row.last_seen_at + timedelta(minutes=self.policy.idle_minutes)
            if row.expires_at <= now or idle_limit <= now:
                row.revoked_at, row.revoked_reason = now, "expired"
                return None
            if user is None or not user.is_active or user.deleted_at is not None:
                row.revoked_at, row.revoked_reason = now, "user_disabled"
                return None
            if (now - row.last_seen_at).total_seconds() > 30:
                row.last_seen_at = now  # actividad (se limita la escritura a una cada 30 s)
            overrides = self._overrides(session, user.id)
            role = "service" if user.is_service else user.role.value
            return Identity(
                user.id,
                user.username,
                role,
                user.is_service,
                row.id,
                effective_levels(role, overrides),
            )

    def logout(self, token: str) -> bool:
        with self.db.transaction() as session:
            row = session.scalar(
                select(AuthSession).where(AuthSession.token_hash == token_hash(token))
            )
            if row is None or row.revoked_at is not None:
                return False
            row.revoked_at, row.revoked_reason = utcnow(), "logout"
            return True

    def revoke_session(self, session_id: str, reason: str = "revoked") -> bool:
        with self.db.transaction() as session:
            row = session.get(AuthSession, session_id)
            if row is None or row.revoked_at is not None:
                return False
            row.revoked_at, row.revoked_reason = utcnow(), reason
            return True

    def revoke_user(self, user_id: str, reason: str = "revoked") -> int:
        with self.db.transaction() as session:
            return self._revoke_user(session, user_id, reason)

    @staticmethod
    def _revoke_user(session: Session, user_id: str, reason: str) -> int:
        result = session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=utcnow(), revoked_reason=reason)
        )
        return int(getattr(result, "rowcount", 0) or 0)

    def active_sessions(self) -> list[dict[str, Any]]:
        now = utcnow()
        with self.db.transaction() as session:
            rows = session.execute(
                select(AuthSession, User)
                .join(User, User.id == AuthSession.user_id)
                .where(AuthSession.revoked_at.is_(None), AuthSession.expires_at > now)
                .order_by(AuthSession.last_seen_at.desc())
            ).all()
            idle = timedelta(minutes=self.policy.idle_minutes)
            return [self._session_view(s, u) for s, u in rows if s.last_seen_at + idle > now]

    @staticmethod
    def _session_view(row: AuthSession, user: User) -> dict[str, Any]:
        return {
            "id": row.id,
            "username": user.username,
            "role": user.role.value,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "expires_at": row.expires_at.isoformat(),
            "last_seen_at": row.last_seen_at.isoformat() if row.last_seen_at else None,
            "client": row.client,
        }

    # --- permisos -------------------------------------------------------------------------
    @staticmethod
    def _overrides(session: Session, user_id: str) -> dict[str, str]:
        rows = session.scalars(select(UserPermission).where(UserPermission.user_id == user_id))
        return {r.module: r.level for r in rows}

    def permissions(self, user_id: str) -> dict[str, Any]:
        with self.db.transaction() as session:
            user = session.get(User, user_id)
            if user is None or user.deleted_at is not None:
                raise AuthError("Usuario no encontrado", "not_found")
            overrides = self._overrides(session, user_id)
            role = "service" if user.is_service else user.role.value
            levels = effective_levels(role, overrides)
            return {
                "user_id": user.id,
                "username": user.username,
                "role": role,
                "overrides": overrides,
                "effective": {m: lvl.name for m, lvl in sorted(levels.items())},
            }

    def grant(self, user_id: str, module: str, level: str, *, by: str) -> dict[str, Any]:
        parsed = Level.parse(level)
        if module not in MODULES:
            raise AuthError(f"Módulo desconocido: {module}", "invalid")
        with self.db.transaction() as session:
            user = session.get(User, user_id)
            if user is None or user.deleted_at is not None:
                raise AuthError("Usuario no encontrado", "not_found")
            if user.is_service and parsed >= Level.EXECUTE:
                raise AuthError(
                    "Una cuenta de servicio (IA) no puede ejecutar ni administrar", "forbidden"
                )
            row = session.scalar(
                select(UserPermission).where(
                    UserPermission.user_id == user_id, UserPermission.module == module
                )
            )
            if row is None:
                row = UserPermission(
                    user_id=user_id, module=module, level=parsed.name, granted_by=by
                )
                session.add(row)
            else:
                row.level, row.granted_by, row.granted_at = parsed.name, by, utcnow()
        return self.permissions(user_id)

    def reset_permission(self, user_id: str, module: str) -> dict[str, Any]:
        with self.db.transaction() as session:
            row = session.scalar(
                select(UserPermission).where(
                    UserPermission.user_id == user_id, UserPermission.module == module
                )
            )
            if row is not None:
                session.delete(row)
        return self.permissions(user_id)

    def locked_accounts(self) -> list[dict[str, Any]]:
        now: datetime = utcnow()
        with self.db.transaction() as session:
            rows = session.scalars(select(User).where(User.locked_until > now)).all()
            return [
                {"username": u.username, "locked_until": u.locked_until.isoformat()}
                for u in rows
                if u.locked_until is not None
            ]
