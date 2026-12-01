"""Comandos ``stanley security``: configurar el propietario, recuperar el acceso y ver el estado.

Las contraseñas se piden con ``getpass`` (no se ven al escribir ni quedan en el historial de la
terminal) o se leen de una variable de entorno indicada con ``--password-env``; nunca se pasan
como argumento de la línea de órdenes.
"""

from __future__ import annotations

import argparse
import getpass
import os
from collections.abc import Callable
from typing import Any

from sqlalchemy import select

HELP = "Seguridad: propietario, contraseñas, bloqueos y estado"


def add_parser(sub: Any) -> None:
    security = sub.add_parser("security", help=HELP)
    commands = security.add_subparsers(dest="security_command")
    boot = commands.add_parser("bootstrap", help="Crea el primer propietario")
    boot.add_argument("username")
    boot.add_argument("--password-env", help="Variable de entorno con la contraseña")
    reset = commands.add_parser("set-password", help="Cambia la contraseña (cierra sus sesiones)")
    reset.add_argument("username")
    reset.add_argument("--password-env", help="Variable de entorno con la contraseña")
    unlock = commands.add_parser("unlock", help="Desbloquea una cuenta")
    unlock.add_argument("username")
    commands.add_parser("status", help="Estado de seguridad (sesiones, bloqueos, eventos)")


def _password(args: argparse.Namespace) -> str:
    if args.password_env:
        value = os.environ.get(args.password_env, "")
        if not value:
            raise SystemExit(f"La variable {args.password_env} está vacía")
        return value
    first = getpass.getpass("Contraseña nueva: ")
    if first != getpass.getpass("Repítela: "):
        raise SystemExit("Las contraseñas no coinciden")
    return first


def _with_security(action: Callable[[Any, argparse.Namespace], int]) -> Callable[..., int]:
    def run(kernel: Any, args: argparse.Namespace) -> int:
        from stanley.backend.config import BackendSettings
        from stanley.backend.db import Database
        from stanley.backend.db.migrate import upgrade
        from stanley.security import SecretsManager, SecurityEngine

        settings = BackendSettings.load()
        db = Database(settings.database_url)
        try:
            upgrade(db)
            engine = SecurityEngine(
                db,
                kernel.audit,
                sandbox_dir=settings.kernel.home / "sandbox",
                policy=settings.auth,
                secrets=SecretsManager(settings.sensitive_env),
            )
            return action(engine, args)
        finally:
            db.dispose()

    return run


def _user_id(engine: Any, username: str) -> str:
    from stanley.backend.db.models import User

    with engine.db.transaction() as session:
        user_id = session.scalar(select(User.id).where(User.username == username))
    if user_id is None:
        raise SystemExit(f"No existe el usuario {username}")
    return str(user_id)


def _bootstrap(engine: Any, args: argparse.Namespace) -> int:
    from stanley.security import AuthError

    try:
        engine.auth.bootstrap(args.username, _password(args))
    except AuthError as exc:
        print(f"No se pudo: {exc}")
        return 1
    engine.audit.record(
        "bootstrap", args.username, result="ok", module="security", details={"via": "cli"}
    )
    print(f"Propietario «{args.username}» creado. Inicia sesión en /acceso.")
    return 0


def _set_password(engine: Any, args: argparse.Namespace) -> int:
    from stanley.security import AuthError

    try:
        engine.auth.set_password(_user_id(engine, args.username), _password(args))
    except AuthError as exc:
        print(f"No se pudo: {exc}")
        return 1
    engine.audit.record(
        "password_set",
        "cli",
        result="ok",
        module="security",
        severity="medium",
        details={"username": args.username},
    )
    print("Contraseña cambiada; sus sesiones abiertas se han cerrado.")
    return 0


def _unlock(engine: Any, args: argparse.Namespace) -> int:
    engine.auth.unlock(_user_id(engine, args.username))
    engine.audit.record(
        "account_unlocked",
        "cli",
        result="ok",
        module="security",
        details={"username": args.username},
    )
    print(f"Cuenta «{args.username}» desbloqueada.")
    return 0


def _status(engine: Any, _: argparse.Namespace) -> int:
    status = engine.status()
    auth = status["auth"]
    print(f"Propietario configurado : {'sí' if auth['configured'] else 'NO'}")
    print(f"Sesiones activas        : {auth['active_sessions']}")
    print(f"Cuentas bloqueadas      : {len(auth['locked_accounts'])}")
    for name, count in sorted(status["last_24h"]["events"].items()):
        print(f"  {name:<20} {count}")
    sandbox = status["sandbox"]
    print(
        f"Sandbox: recursos={sandbox['resources']} red_aislada={sandbox['network_isolation']} "
        f"archivos_aislados={sandbox['filesystem_isolation']}"
    )
    return 0


def handlers() -> dict[tuple[str | None, str | None], Callable[..., int]]:
    return {
        ("security", "bootstrap"): _with_security(_bootstrap),
        ("security", "set-password"): _with_security(_set_password),
        ("security", "unlock"): _with_security(_unlock),
        ("security", "status"): _with_security(_status),
    }
