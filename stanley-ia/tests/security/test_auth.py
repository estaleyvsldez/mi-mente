"""Authentication Manager y Permission System (con la base de datos real)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, text

from stanley.backend.db import Database
from stanley.backend.db.base import utcnow
from stanley.backend.db.migrate import upgrade
from stanley.backend.db.models import AuthSession, User, UserRole
from stanley.security import AuthError, AuthManager, AuthPolicy, Level, route_permission
from stanley.security.auth import hash_password, verify_password

PASSWORD = "clave-larga-de-prueba-9"  # noqa: S105  # pragma: allowlist secret
FAST = AuthPolicy(scrypt_n=2**14, max_failed=3, lockout_minutes=15, idle_minutes=30)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(f"sqlite:///{(tmp_path / 'a.db').as_posix()}")
    upgrade(database)
    yield database
    database.dispose()


@pytest.fixture
def auth(db: Database) -> AuthManager:
    manager = AuthManager(db, FAST)
    manager.bootstrap("ana", PASSWORD)
    return manager


def test_password_hash_is_scrypt_salted_and_verifiable() -> None:
    first, second = hash_password(PASSWORD, n=2**14), hash_password(PASSWORD, n=2**14)
    assert first.startswith("scrypt$16384$8$1$")
    assert first != second  # sal distinta en cada hash
    assert PASSWORD not in first
    assert verify_password(PASSWORD, first)
    assert not verify_password("otra-clave-cualquiera", first)
    assert not verify_password(PASSWORD, "texto-plano")
    with pytest.raises(ValueError, match="débil"):
        hash_password(PASSWORD, n=2**10)


def test_passwords_are_never_stored_in_plain_text(db: Database, auth: AuthManager) -> None:
    with db.transaction() as session:
        dump = " ".join(str(v) for v in session.execute(text("SELECT * FROM users")).one())
        assert PASSWORD not in dump


@pytest.mark.parametrize("bad", ["corta", "ana", "123456789012", "aaaaaaaaaaaaaaaa"])
def test_password_policy(db: Database, bad: str) -> None:
    with pytest.raises(AuthError) as info:
        AuthManager(db, FAST).bootstrap("ana", bad)
    assert info.value.code == "weak"


def test_bootstrap_only_once(auth: AuthManager) -> None:
    assert not auth.needs_bootstrap()
    with pytest.raises(AuthError) as info:
        auth.bootstrap("mallory", "otra-clave-larga-123")
    assert info.value.code == "already_set"


def test_login_session_and_logout(db: Database, auth: AuthManager) -> None:
    token, _ = auth.login("ana", PASSWORD, client="127.0.0.1")
    identity = auth.authenticate(token)
    assert identity is not None
    assert identity.actor == "ana"
    assert identity.role == "owner"
    assert identity.can("security", Level.ADMIN)
    with db.transaction() as session:  # solo se guarda el hash del token
        stored = session.scalars(select(AuthSession.token_hash)).all()
    assert token not in stored
    assert len(stored[0]) == 64
    assert auth.logout(token)
    assert auth.authenticate(token) is None
    assert not auth.logout(token)


def test_wrong_credentials_are_generic_and_lock_the_account(auth: AuthManager) -> None:
    with pytest.raises(AuthError) as unknown:
        auth.login("nadie", PASSWORD)
    with pytest.raises(AuthError) as wrong:
        auth.login("ana", "incorrecta-123456")
    assert str(unknown.value) == str(wrong.value)  # no revela si el usuario existe
    with pytest.raises(AuthError):
        auth.login("ana", "incorrecta-123456")
    with pytest.raises(AuthError) as locked:
        auth.login("ana", "incorrecta-123456")
    assert locked.value.code == "locked_now"
    with pytest.raises(AuthError) as still:
        auth.login("ana", PASSWORD)  # ni con la contraseña correcta mientras dure el bloqueo
    assert still.value.code == "locked"
    assert auth.locked_accounts()[0]["username"] == "ana"


def test_lockout_expires(db: Database, auth: AuthManager) -> None:
    for _ in range(3):
        with pytest.raises(AuthError):
            auth.login("ana", "incorrecta-123456")
    with db.transaction() as session:
        user = session.scalar(select(User).where(User.username == "ana"))
        assert user is not None
        user.locked_until = utcnow() - timedelta(seconds=1)
    token, _ = auth.login("ana", PASSWORD)
    assert auth.authenticate(token) is not None


def test_sessions_expire_by_time_and_inactivity(db: Database, auth: AuthManager) -> None:
    token, _ = auth.login("ana", PASSWORD)
    with db.transaction() as session:
        row = session.scalars(select(AuthSession)).one()
        row.last_seen_at = utcnow() - timedelta(minutes=31)  # inactividad > 30 min
    assert auth.authenticate(token) is None
    token, _ = auth.login("ana", PASSWORD)
    with db.transaction() as session:
        row = session.scalars(select(AuthSession).where(AuthSession.revoked_at.is_(None))).one()
        row.expires_at = utcnow() - timedelta(seconds=1)  # caducidad absoluta
    assert auth.authenticate(token) is None


def test_password_change_and_deactivation_revoke_sessions(db: Database, auth: AuthManager) -> None:
    token, _ = auth.login("ana", PASSWORD)
    identity = auth.authenticate(token)
    assert identity is not None
    auth.set_password(identity.user_id, "nueva-clave-larga-456")
    assert auth.authenticate(token) is None
    token, _ = auth.login("ana", "nueva-clave-larga-456")
    with db.transaction() as session:
        user = session.get(User, identity.user_id)
        assert user is not None
        user.is_active = False
    assert auth.authenticate(token) is None


def test_role_permissions_and_overrides(db: Database, auth: AuthManager) -> None:
    with db.transaction() as session:
        viewer = User(username="vera", display_name="V", role=UserRole.VIEWER)
        session.add(viewer)
        session.flush()
        viewer_id = viewer.id
    auth.set_password(viewer_id, "clave-de-vera-123")
    token, _ = auth.login("vera", "clave-de-vera-123")
    identity = auth.authenticate(token)
    assert identity is not None
    assert identity.can("projects", Level.READ)
    assert not identity.can("projects", Level.WRITE)
    assert not identity.can("security", Level.READ)
    auth.grant(viewer_id, "projects", "WRITE", by="ana")
    upgraded = auth.authenticate(token)
    assert upgraded is not None
    assert upgraded.can("projects", Level.WRITE)
    assert not upgraded.can("projects", Level.EXECUTE)
    auth.reset_permission(viewer_id, "projects")
    reset = auth.authenticate(token)
    assert reset is not None
    assert not reset.can("projects", Level.WRITE)


def test_service_accounts_can_never_execute_or_administer(db: Database, auth: AuthManager) -> None:
    with db.transaction() as session:
        bot = User(username="bot", display_name="Bot", role=UserRole.OWNER, is_service=True)
        session.add(bot)
        session.flush()
        bot_id = bot.id
    auth.set_password(bot_id, "clave-del-bot-1234")
    identity = auth.authenticate(auth.login("bot", "clave-del-bot-1234")[0])
    assert identity is not None
    assert identity.actor == "service:bot"  # nunca una persona, aunque su rol diga owner
    assert not identity.can("computer", Level.EXECUTE)
    assert not identity.can("security", Level.READ)
    with pytest.raises(AuthError, match="servicio"):
        auth.grant(bot_id, "computer", "EXECUTE", by="ana")


@pytest.mark.parametrize(
    ("method", "path", "module", "level"),
    [
        ("GET", "/projects", "projects", Level.READ),
        ("POST", "/projects", "projects", Level.WRITE),
        ("POST", "/computer/tasks", "computer", Level.EXECUTE),
        ("POST", "/computer/approvals/x/approve", "computer", Level.EXECUTE),
        ("POST", "/missions/abc/start", "missions", Level.EXECUTE),
        ("POST", "/missions", "missions", Level.WRITE),
        ("POST", "/users", "users", Level.ADMIN),
        ("PUT", "/security/users/x/permissions", "security", Level.ADMIN),
        ("GET", "/security/status", "security", Level.READ),
        ("POST", "/memory/search", "memory", Level.READ),
        ("DELETE", "/memory/memories/x", "memory", Level.WRITE),
        ("POST", "/router/budget/approve", "model_router", Level.ADMIN),
        ("GET", "/auth/me", "system", Level.READ),  # cualquier usuario: su propia sesión
        ("POST", "/auth/logout", "system", Level.READ),
        ("GET", "/ruta/desconocida", "security", Level.ADMIN),  # cerrado por defecto
    ],
)
def test_route_permission_map(method: str, path: str, module: str, level: Level) -> None:
    assert route_permission(method, path) == (module, level)
