"""Línea de comandos de STANLEY.

Comandos de la etapa E0:

* ``stanley --version``
* ``stanley dev doctor``   comprobación del núcleo (rutas, almacenamiento, auditoría, permisos)
* ``stanley audit verify`` verifica la integridad del registro de auditoría
* ``stanley permissions``  lista las acciones registradas y su nivel

Comandos de la etapa E1:

* ``stanley dev languages [--json]`` capacidades reales de cada lenguaje en esta máquina
* ``stanley dev tools [--json]``     estado de cada herramienta (disponible, rota, ausente)
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from collections.abc import Callable, Sequence

from stanley import __version__
from stanley.kernel import Kernel, StanleyError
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
    audit = sub.add_parser("audit", help="Registro de auditoría")
    audit_sub = audit.add_subparsers(dest="audit_command")
    audit_sub.add_parser("verify", help="Verifica la integridad del registro")
    sub.add_parser("permissions", help="Lista las acciones y sus niveles")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers: dict[tuple[str | None, str | None], Callable[[Kernel, argparse.Namespace], int]] = {
        ("dev", "doctor"): _cmd_doctor,
        ("dev", "languages"): _cmd_languages,
        ("dev", "tools"): _cmd_tools,
        ("audit", "verify"): _cmd_audit_verify,
        ("permissions", None): _cmd_permissions,
    }
    key = (args.command, getattr(args, "dev_command", None) or getattr(args, "audit_command", None))
    handler = handlers.get(key)
    if handler is None:
        parser.print_help()
        return 1
    try:
        with Kernel.open() as kernel:
            return handler(kernel, args)
    except StanleyError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
