"""Línea de comandos de STANLEY.

Comandos de la etapa E0:

* ``stanley --version``
* ``stanley dev doctor``   comprobación del núcleo (rutas, almacenamiento, auditoría, permisos)
* ``stanley audit verify`` verifica la integridad del registro de auditoría
* ``stanley permissions``  lista las acciones registradas y su nivel

Comandos de la etapa E1:

* ``stanley dev languages [--json]`` capacidades reales de cada lenguaje en esta máquina
* ``stanley dev tools [--json]``     estado de cada herramienta (disponible, rota, ausente)

Bloque 4:

* ``stanley dev verify [--full] [--json] [--report RUTA]`` validación del entorno de desarrollo

Bloque 5 (backend):

* ``stanley backend serve [--host H] [--port P]`` arranca la API (Ctrl+C para detenerla)
* ``stanley backend migrate [--revision R]``       aplica migraciones de la base de datos
* ``stanley backend status``                       revisión del esquema y filas por tabla

STANLEY CYBER (solo lectura; las auditorías se ejecutan por la API con autorización):

* ``stanley cyber status``   postura de seguridad, correlaciones y ejecuciones recientes
* ``stanley cyber checks``   comprobaciones implementadas
* ``stanley cyber tools``    herramientas de seguridad externas detectadas
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from stanley import __version__
from stanley.backend.config import BackendSettings
from stanley.devenv.verify import Status, Verifier, find_project_dir, summarize, to_markdown
from stanley.kernel import Kernel, StanleyError
from stanley.kernel.env import default_env_file, load_dotenv
from stanley.router import cli as router_cli
from stanley.security import cli as security_cli
from stanley.tools.service import DiscoveryReport, build_catalog, discover

_STATE_MARK = {"completo": "✔", "parcial": "◐", "sin herramienta": "✘"}


def _cmd_doctor(kernel: Kernel, _: argparse.Namespace) -> int:
    s = kernel.settings
    print(f"STANLEY {__version__}")
    print(f"Python      : {platform.python_version()} ({platform.system()} {platform.machine()})")
    print(f"Directorio  : {s.home}")
    print(f"Auditoría   : {s.audit_path}")
    print(f"Base de datos: {s.db_path}")
    kernel.store.put("system.health", "doctor", {"ok": True, "version": __version__})
    stored = kernel.store.get("system.health", "doctor")
    storage_ok = stored is not None and stored.data.get("ok") is True
    print(f"Almacenamiento: {'OK' if storage_ok else 'FALLO'}")
    kernel.audit.append("system.doctor", "cli", {"version": __version__})
    result = kernel.audit.verify()
    audit_ok = result.ok
    detail = (
        f"{result.records} registros" if audit_ok else f"línea {result.error_line}: {result.reason}"
    )
    print(f"Auditoría   : {'OK' if audit_ok else 'FALLO'} ({detail})")
    print(f"Permisos    : {len(kernel.policy.actions())} acciones registradas, denegar por defecto")
    return 0 if storage_ok and audit_ok else 1


def _cmd_audit_verify(kernel: Kernel, _: argparse.Namespace) -> int:
    result = kernel.audit.verify()
    if result.ok:
        print(f"Auditoría íntegra: {result.records} registros.")
        return 0
    print(
        f"AUDITORÍA ALTERADA en la línea {result.error_line}: {result.reason} "
        f"({result.records} registros válidos antes del fallo).",
        file=sys.stderr,
    )
    return 2


def _cmd_permissions(kernel: Kernel, _: argparse.Namespace) -> int:
    for action in kernel.policy.actions():
        print(f"{action.level.name:<9} {action.name:<28} {action.description}")
    return 0


def _run_discovery(kernel: Kernel) -> DiscoveryReport:
    catalog, plugins = build_catalog()
    return discover(kernel, catalog, plugins=plugins)


def _print_footer(report: DiscoveryReport) -> None:
    for plugin in report.plugins:
        state = "OK" if plugin.ok else f"ERROR ({plugin.error})"
        print(f"Plugin {plugin.name} [{plugin.source}]: {state}")
    for problem in report.catalog_problems:
        print(f"Aviso de catálogo: {problem}")
    print(f"Instantánea guardada: {report.snapshot_id}")


def _cmd_languages(kernel: Kernel, args: argparse.Namespace) -> int:
    report = _run_discovery(kernel)
    if args.json:
        print(json.dumps([c.to_dict() for c in report.capabilities], ensure_ascii=False, indent=2))
        return 0
    print(f"{'':2}{'Lenguaje':<12}{'Nivel':<7}{'Estado':<17}Roles sin herramienta")
    for cap in report.capabilities:
        mark = _STATE_MARK[cap.state.value]
        missing = ", ".join(role.value for role in cap.missing_roles) or "-"
        print(
            f"{mark:2}{cap.language.name:<12}{cap.language.tier.value:<7}"
            f"{cap.state.value:<17}{missing}"
        )
    _print_footer(report)
    return 0


def _cmd_tools(kernel: Kernel, args: argparse.Namespace) -> int:
    report = _run_discovery(kernel)
    statuses = sorted(report.statuses.values(), key=lambda s: s.tool_id)
    if args.json:
        print(json.dumps([s.to_dict() for s in statuses], ensure_ascii=False, indent=2))
        return 0
    for status in statuses:
        version = status.version or "-"
        where = " — ".join(part for part in (status.path, status.detail) if part)
        print(f"{status.state.value:<10}{status.tool_id:<28}{version:<14}{where}")
    _print_footer(report)
    return 0


def _cmd_verify(kernel: Kernel, args: argparse.Namespace) -> int:
    project_dir = find_project_dir()
    if project_dir is None:
        print("No se encontró el proyecto stanley (pyproject.toml).", file=sys.stderr)
        return 1
    checks = Verifier(project_dir, full=args.full).run()
    totals = summarize(checks)
    kernel.audit.append("dev.verify", "cli", {"full": args.full, **totals})
    if args.report:
        report = Path(args.report)
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(to_markdown(checks), encoding="utf-8")
    if args.json:
        print(json.dumps([c.to_dict() for c in checks], ensure_ascii=False, indent=2))
    else:
        for check in checks:
            print(f"{check.status.value:<8} {check.title:<40} {check.detail}")
        print("Resumen: " + ", ".join(f"{k} {v}" for k, v in totals.items()))
    return 1 if totals[Status.FAIL.value] else 0


def _backend_settings(args: argparse.Namespace) -> BackendSettings:
    overrides = {
        key: str(value)
        for key, value in (
            ("STANLEY_API_HOST", getattr(args, "host", None)),
            ("STANLEY_API_PORT", getattr(args, "port", None)),
        )
        if value is not None
    }
    return BackendSettings.load({**os.environ, **overrides})


def _cmd_backend_serve(kernel: Kernel, args: argparse.Namespace) -> int:
    from stanley.backend.server import serve

    settings = _backend_settings(args)
    print(f"STANLEY backend en http://{settings.host}:{settings.port}  (docs: /api/docs)")
    serve(settings)
    return 0


def _cmd_backend_migrate(kernel: Kernel, args: argparse.Namespace) -> int:
    from stanley.backend.db import Database
    from stanley.backend.db.migrate import current_revision, upgrade

    db = Database(_backend_settings(args).database_url)
    try:
        before = current_revision(db)
        upgrade(db, args.revision)
        after = current_revision(db)
    finally:
        db.dispose()
    kernel.audit.append("backend.migrate", "cli", {"from": before, "to": after})
    print(f"Migración: {before or '(vacía)'} -> {after}")
    return 0


def _cmd_backend_status(kernel: Kernel, args: argparse.Namespace) -> int:
    from stanley.backend.db import Database
    from stanley.backend.db.migrate import current_revision, head_revision
    from stanley.backend.services.system import table_counts

    settings = _backend_settings(args)
    db = Database(settings.database_url)
    try:
        latency = db.ping()
        revision, head = current_revision(db), head_revision()
        print(f"Base de datos : {settings.public_view()['database_engine']} ({latency:.1f} ms)")
        print(f"Esquema       : {revision or '(sin migrar)'} / head {head}")
        if revision == head:
            with db.transaction() as session:
                for table, count in table_counts(session).items():
                    print(f"  {table:<16} {count}")
    finally:
        db.dispose()
    return 0 if revision == head else 1


def _cyber_print(kind: str) -> int:
    from stanley.cyber import CyberService
    from stanley.cyber.tools import inventory

    if kind == "tools":
        for row in inventory():
            print(f"{row['installed']:<9} {row['integration']:<9} {row['id']:<11} {row['purpose']}")
        return 0
    service = CyberService.open()
    try:
        if kind == "checks":
            for check in service.checks():
                print(
                    f"F{check['phase']} {check['operation']:<15} {check['id']:<22} {check['title']}"
                )
        else:
            print(json.dumps(service.status(), ensure_ascii=False, indent=2))
    finally:
        service.close()
    return 0


def _cmd_cyber_status(kernel: Kernel, _: argparse.Namespace) -> int:
    return _cyber_print("status")


def _cmd_cyber_checks(kernel: Kernel, _: argparse.Namespace) -> int:
    return _cyber_print("checks")


def _cmd_cyber_tools(kernel: Kernel, _: argparse.Namespace) -> int:
    return _cyber_print("tools")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stanley", description="STANLEY IA")
    parser.add_argument("--version", action="version", version=f"stanley {__version__}")
    sub = parser.add_subparsers(dest="command")
    dev = sub.add_parser("dev", help="Herramientas de desarrollo")
    dev_sub = dev.add_subparsers(dest="dev_command")
    dev_sub.add_parser("doctor", help="Comprueba el núcleo")
    for name, text in (
        ("languages", "Capacidades de cada lenguaje"),
        ("tools", "Estado de cada herramienta"),
    ):
        cmd = dev_sub.add_parser(name, help=text)
        cmd.add_argument("--json", action="store_true", help="Salida en JSON")
    verify = dev_sub.add_parser("verify", help="Valida el entorno de desarrollo")
    verify.add_argument("--full", action="store_true", help="Incluye lint, tipos y pruebas")
    verify.add_argument("--json", action="store_true", help="Salida en JSON")
    verify.add_argument("--report", metavar="RUTA", help="Guarda un informe Markdown")
    audit = sub.add_parser("audit", help="Registro de auditoría")
    audit_sub = audit.add_subparsers(dest="audit_command")
    audit_sub.add_parser("verify", help="Verifica la integridad del registro")
    sub.add_parser("permissions", help="Lista las acciones y sus niveles")
    backend = sub.add_parser("backend", help="Backend: API y base de datos")
    backend_sub = backend.add_subparsers(dest="backend_command")
    serve = backend_sub.add_parser("serve", help="Arranca la API")
    serve.add_argument("--host", help="Interfaz (por defecto 127.0.0.1)")
    serve.add_argument("--port", type=int, help="Puerto (por defecto 8765)")
    migrate = backend_sub.add_parser("migrate", help="Aplica migraciones")
    migrate.add_argument("--revision", default="head", help="Revisión destino (head)")
    backend_sub.add_parser("status", help="Estado de la base de datos")
    cyber = sub.add_parser("cyber", help="STANLEY CYBER (consultas de solo lectura)")
    cyber_sub = cyber.add_subparsers(dest="cyber_command")
    for name, text in (
        ("status", "Postura de seguridad"),
        ("checks", "Comprobaciones"),
        ("tools", "Herramientas externas"),
    ):
        cyber_sub.add_parser(name, help=text)
    router_cli.add_parser(sub)
    security_cli.add_parser(sub)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers: dict[tuple[str | None, str | None], Callable[[Kernel, argparse.Namespace], int]] = {
        ("dev", "doctor"): _cmd_doctor,
        ("dev", "languages"): _cmd_languages,
        ("dev", "tools"): _cmd_tools,
        ("dev", "verify"): _cmd_verify,
        ("backend", "serve"): _cmd_backend_serve,
        ("backend", "migrate"): _cmd_backend_migrate,
        ("backend", "status"): _cmd_backend_status,
        ("cyber", "status"): _cmd_cyber_status,
        ("cyber", "checks"): _cmd_cyber_checks,
        ("cyber", "tools"): _cmd_cyber_tools,
        ("audit", "verify"): _cmd_audit_verify,
        ("permissions", None): _cmd_permissions,
        **router_cli.handlers(),
        **security_cli.handlers(),
    }
    sub_command = (
        getattr(args, "dev_command", None)
        or getattr(args, "audit_command", None)
        or getattr(args, "backend_command", None)
        or getattr(args, "cyber_command", None)
        or getattr(args, "router_command", None)
        or getattr(args, "security_command", None)
    )
    key = (args.command, sub_command)
    handler = handlers.get(key)
    if handler is None:
        parser.print_help()
        return 1
    try:
        load_dotenv(default_env_file())  # nunca sobrescribe el entorno real
        with Kernel.open() as kernel:
            return handler(kernel, args)
    except StanleyError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
