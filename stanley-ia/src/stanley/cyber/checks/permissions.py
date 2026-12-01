"""Auditoría de permisos de archivos (fase 3, defensa, operación pasiva local).

Recorre una carpeta autorizada SIN seguir enlaces simbólicos y detecta:

* archivos o carpetas escribibles por cualquier usuario (``o+w``);
* archivos sensibles (``.env``, claves, bases de datos, auditoría) legibles por otros usuarios;
* binarios con ``setuid``/``setgid``.

Los permisos se evalúan de forma EFECTIVA: si una carpeta del camino (incluidas las superiores a la
autorizada) impide el paso a «otros» o al «grupo», sus bits de lectura y escritura no cuentan.

Solo POSIX (Linux/WSL/macOS). En Windows los permisos son ACL: la evaluación queda **pendiente** y
se informa como limitación, sin inventar resultados.
"""

from __future__ import annotations

import os
import stat
from fnmatch import fnmatch
from pathlib import Path

from stanley.cyber.checks.base import CheckContext
from stanley.cyber.models import FindingDraft, Reference, Severity

SENSITIVE_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "id_rsa*",
    "id_ed25519*",
    "*.p12",
    "*.pfx",
    "*.db",
    "*.sqlite3",
    "audit.jsonl",
    "credentials*.json",
    "secrets*.json",
)
REFS = [Reference("CWE", "CWE-732"), Reference("OWASP", "A05:2021")]


def _is_sensitive(name: str) -> bool:
    return any(fnmatch(name, pattern) for pattern in SENSITIVE_PATTERNS) and not name.endswith(
        ".example"
    )


def _reach(mode: int, parent: tuple[bool, bool]) -> tuple[bool, bool]:
    """(otros, grupo) pueden atravesar esta carpeta si pueden atravesar la anterior y tiene +x."""
    return parent[0] and bool(mode & stat.S_IXOTH), parent[1] and bool(mode & stat.S_IXGRP)


def _root_reach(root: Path) -> tuple[bool, bool]:
    reach = (True, True)
    for directory in reversed([root, *root.parents]):
        try:
            reach = _reach(directory.stat().st_mode, reach)
        except OSError:
            return (False, False)
    return reach


def _effective_mode(mode: int, reach: tuple[bool, bool]) -> int:
    """Quita los permisos de «otros»/«grupo» si no pueden llegar al archivo por la ruta."""
    if not reach[0]:
        mode &= ~(stat.S_IROTH | stat.S_IWOTH | stat.S_IXOTH)
    if not reach[1]:
        mode &= ~(stat.S_IRGRP | stat.S_IWGRP | stat.S_IXGRP)
    return mode


def _inspect(path: Path, mode: int) -> FindingDraft | None:
    relative = str(path)
    if stat.S_ISREG(mode) and mode & (stat.S_ISUID | stat.S_ISGID):
        return FindingDraft(
            title="Archivo con setuid/setgid",
            severity=Severity.MEDIUM,
            category="defense",
            description=f"{relative} se ejecuta con los privilegios de su propietario o grupo.",
            recommendation="Confirma que es necesario; si no, retira el bit con chmod u-s,g-s.",
            evidence={"path": relative, "mode": oct(stat.S_IMODE(mode))},
            references=[Reference("CWE", "CWE-250"), *REFS],
        )
    if mode & stat.S_IWOTH and not (stat.S_ISDIR(mode) and mode & stat.S_ISVTX):
        return FindingDraft(
            title="Escribible por cualquier usuario",
            severity=Severity.HIGH if _is_sensitive(path.name) else Severity.MEDIUM,
            category="defense",
            description=f"{relative} puede ser modificado por cualquier usuario del sistema.",
            recommendation="Quita el permiso de escritura a otros: chmod o-w.",
            evidence={"path": relative, "mode": oct(stat.S_IMODE(mode))},
            references=REFS,
        )
    if stat.S_ISREG(mode) and _is_sensitive(path.name) and mode & (stat.S_IROTH | stat.S_IRGRP):
        return FindingDraft(
            title="Archivo sensible legible por otros usuarios",
            severity=Severity.HIGH,
            category="defense",
            description=f"{relative} (posibles secretos o datos) es legible por grupo u otros.",
            recommendation="Restringe el acceso al propietario: chmod 600.",
            evidence={"path": relative, "mode": oct(stat.S_IMODE(mode))},
            references=[Reference("CWE", "CWE-200"), *REFS],
        )
    return None


def run(ctx: CheckContext) -> None:
    if os.name == "nt":
        ctx.outcome.supported = False
        ctx.outcome.limitations.append(
            "Windows usa ACL: la auditoría de permisos de Windows está pendiente (no evaluada)."
        )
        return
    root = Path(ctx.target.value)
    if not root.exists():
        raise FileNotFoundError(f"No existe: {root}")
    ctx.action("list_dir", f"recorrido de {root} sin seguir enlaces simbólicos")
    scanned = 0
    reach: dict[str, tuple[bool, bool]] = {str(root): _root_reach(root)}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        parent_reach = reach.get(dirpath, (False, False))
        for name in [*dirnames, *filenames]:
            if scanned >= ctx.settings.max_files_scanned:
                ctx.outcome.limitations.append(
                    f"Límite de {ctx.settings.max_files_scanned} entradas: recorrido parcial"
                )
                ctx.outcome.inventory["scanned"] = scanned
                return
            path = Path(dirpath) / name
            try:
                mode = path.lstat().st_mode
            except OSError:
                continue
            scanned += 1
            if stat.S_ISLNK(mode):
                continue
            if stat.S_ISDIR(mode):
                reach[str(path)] = _reach(mode, parent_reach)
            finding = _inspect(path, _effective_mode(mode, parent_reach))
            if finding is not None:
                ctx.outcome.findings.append(finding)
    ctx.outcome.inventory["scanned"] = scanned
    ctx.action("analyze", f"{scanned} entradas evaluadas")
