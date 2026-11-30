"""Validación del entorno de desarrollo (``stanley dev verify``).

Comprueba, sin modificar nada del proyecto, que el entorno está listo para trabajar:
intérprete, entorno virtual, dependencias, herramientas, Git (integridad, exclusión de secretos,
hooks), documentación obligatoria y núcleo de STANLEY. Con ``full=True`` ejecuta además lint,
formato, tipos y pruebas con cobertura.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from stanley.kernel import Kernel, Settings


class Status(StrEnum):
    OK = "OK"
    WARN = "AVISO"
    FAIL = "FALLO"
    SKIP = "OMITIDO"


@dataclass(frozen=True)
class Check:
    id: str
    title: str
    status: Status
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data


DEV_MODULES = ("pytest", "pytest_cov", "ruff", "mypy", "pip_audit", "pre_commit", "detect_secrets")
REQUIRED_FILES = (
    "README.md",
    "DEVELOPMENT.md",
    "INSTALLATION.md",
    "ARCHITECTURE.md",
    "CHANGELOG.md",
    ".env.example",
    "requirements/dev.lock.txt",
)
REPO_REQUIRED_FILES = (".gitignore", ".gitattributes", ".editorconfig", ".pre-commit-config.yaml")
#: Rutas que SIEMPRE deben estar excluidas de Git.
MUST_IGNORE = (
    ".env",
    "stanley-ia/.env",
    "diagnostico.txt",
    "id_rsa",
    "clave.pem",
    "clave.key",
    "stanley-ia/.stanley/audit.jsonl",
    "datos.db",
)
#: Archivos rastreados que delatan un secreto o datos locales.
SENSITIVE_TRACKED = re.compile(
    r"(^|/)(\.env(\..+)?|id_rsa[^/]*|id_ed25519[^/]*|[^/]+\.(pem|key|p12|pfx|db|sqlite3|jsonl))$"
)

Runner = Callable[[Sequence[str], Path], "subprocess.CompletedProcess[str]"]


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - comandos fijos, sin shell
        list(command),
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        check=False,
    )


def find_project_dir(start: Path | None = None) -> Path | None:
    """Busca hacia arriba el ``pyproject.toml`` del paquete ``stanley``."""
    candidates = [start or Path.cwd(), Path(__file__).resolve().parents[3]]
    for base in candidates:
        for directory in (base, *base.parents):
            pyproject = directory / "pyproject.toml"
            if pyproject.is_file() and _project_name(pyproject) == "stanley":
                return directory
    return None


def _project_name(pyproject: Path) -> str | None:
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    name = data.get("project", {}).get("name")
    return name if isinstance(name, str) else None


class Verifier:
    def __init__(self, project_dir: Path, *, full: bool = False, runner: Runner = _run) -> None:
        self.project_dir = project_dir
        self.full = full
        self.runner = runner
        self.repo_dir = self._git_toplevel()

    # --- utilidades ---------------------------------------------------------------------------
    def _git(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.runner(["git", *args], self.repo_dir or self.project_dir)

    def _git_toplevel(self) -> Path | None:
        if shutil.which("git") is None:
            return None
        result = self.runner(["git", "rev-parse", "--show-toplevel"], self.project_dir)
        return Path(result.stdout.strip()) if result.returncode == 0 else None

    # --- comprobaciones -----------------------------------------------------------------------
    def check_python(self) -> Check:
        data = tomllib.loads((self.project_dir / "pyproject.toml").read_text(encoding="utf-8"))
        required = str(data["project"]["requires-python"]).removeprefix(">=")
        minimum = tuple(int(part) for part in required.split("."))
        current = sys.version_info[: len(minimum)]
        version = ".".join(map(str, sys.version_info[:3]))
        if current >= minimum:
            return Check("python", "Versión de Python", Status.OK, f"{version} (>= {required})")
        return Check("python", "Versión de Python", Status.FAIL, f"{version} < {required}")

    def check_virtualenv(self) -> Check:
        if sys.prefix != sys.base_prefix:
            return Check("venv", "Entorno virtual", Status.OK, sys.prefix)
        return Check(
            "venv", "Entorno virtual", Status.WARN, "no activo: usa .venv (ver INSTALLATION.md)"
        )

    def check_dev_modules(self) -> Check:
        missing = [m for m in DEV_MODULES if importlib.util.find_spec(m) is None]
        if missing:
            detail = "faltan: " + ", ".join(missing) + " (pip install -r requirements/dev.lock.txt)"
            return Check("dev-deps", "Dependencias de desarrollo", Status.FAIL, detail)
        return Check("dev-deps", "Dependencias de desarrollo", Status.OK, ", ".join(DEV_MODULES))

    def check_pip(self) -> Check:
        result = self.runner([sys.executable, "-m", "pip", "check"], self.project_dir)
        lines = (result.stdout or result.stderr).strip().splitlines()
        status = Status.OK if result.returncode == 0 else Status.FAIL
        detail = lines[-1] if lines else f"código de salida {result.returncode}"
        return Check("pip-check", "Coherencia de dependencias (pip check)", status, detail)

    def check_tools(self) -> Check:
        found = {name: shutil.which(name) is not None for name in ("git", "node", "npm", "code")}
        if not found["git"]:
            return Check("tools", "Herramientas externas", Status.FAIL, "git no está en el PATH")
        missing = [name for name, ok in found.items() if not ok]
        if missing:
            detail = "git OK; no encontradas (opcionales por ahora): " + ", ".join(missing)
            return Check("tools", "Herramientas externas", Status.WARN, detail)
        return Check("tools", "Herramientas externas", Status.OK, "git, node, npm, code")

    def check_required_files(self) -> Check:
        missing = [f for f in REQUIRED_FILES if not (self.project_dir / f).is_file()]
        if self.repo_dir is not None:
            missing += [f for f in REPO_REQUIRED_FILES if not (self.repo_dir / f).is_file()]
        if missing:
            return Check(
                "files", "Archivos obligatorios", Status.FAIL, "faltan: " + ", ".join(missing)
            )
        count = len(REQUIRED_FILES) + len(REPO_REQUIRED_FILES)
        return Check("files", "Archivos obligatorios", Status.OK, f"{count} presentes")

    def check_git_integrity(self) -> Check:
        if self.repo_dir is None:
            return Check("git-fsck", "Integridad de Git", Status.FAIL, "no es un repositorio Git")
        result = self._git("fsck", "--no-progress", "--connectivity-only")
        if result.returncode != 0:
            return Check("git-fsck", "Integridad de Git", Status.FAIL, result.stderr.strip()[:200])
        branch = self._git("branch", "--show-current").stdout.strip() or "(HEAD separado)"
        dirty = [line for line in self._git("status", "--porcelain").stdout.splitlines() if line]
        if dirty:
            detail = f"rama {branch}; {len(dirty)} cambios sin confirmar"
            return Check("git-fsck", "Integridad de Git", Status.WARN, detail)
        return Check("git-fsck", "Integridad de Git", Status.OK, f"rama {branch}; árbol limpio")

    def check_git_ignores(self) -> Check:
        if self.repo_dir is None:
            return Check("git-ignore", "Exclusión de secretos", Status.SKIP, "sin repositorio")
        not_ignored = [p for p in MUST_IGNORE if self._git("check-ignore", "-q", p).returncode != 0]
        if not_ignored:
            detail = "NO excluidos: " + ", ".join(not_ignored)
            return Check("git-ignore", "Exclusión de secretos", Status.FAIL, detail)
        return Check("git-ignore", "Exclusión de secretos", Status.OK, f"{len(MUST_IGNORE)} rutas")

    def check_tracked_secrets(self) -> Check:
        if self.repo_dir is None:
            return Check("git-secrets", "Secretos rastreados", Status.SKIP, "sin repositorio")
        files = self._git("ls-files").stdout.splitlines()
        suspicious = [
            f for f in files if SENSITIVE_TRACKED.search(f) and not f.endswith(".example")
        ]
        if suspicious:
            detail = "archivos sensibles en Git: " + ", ".join(suspicious[:10])
            return Check("git-secrets", "Secretos rastreados", Status.FAIL, detail)
        return Check("git-secrets", "Secretos rastreados", Status.OK, f"{len(files)} archivos")

    def check_hooks(self) -> Check:
        if self.repo_dir is None:
            return Check("hooks", "Hooks de Git", Status.SKIP, "sin repositorio")
        hooks_dir = Path(self._git("rev-parse", "--git-path", "hooks").stdout.strip())
        if not hooks_dir.is_absolute():
            hooks_dir = self.repo_dir / hooks_dir
        installed = [
            name
            for name in ("pre-commit", "pre-push")
            if "pre-commit" in _read_text(hooks_dir / name)
        ]
        if len(installed) == 2:
            return Check("hooks", "Hooks de Git", Status.OK, "pre-commit y pre-push")
        detail = "no instalados: python -m pre_commit install (ver DEVELOPMENT.md)"
        return Check("hooks", "Hooks de Git", Status.WARN, detail)

    def check_env_file(self) -> Check:
        env_path = (self.repo_dir or self.project_dir) / ".env"
        local = self.project_dir / ".env"
        present = [p for p in {env_path, local} if p.is_file()]
        if not present:
            return Check("env", "Archivo .env", Status.OK, "no existe (opcional)")
        if os.name != "nt":
            exposed = [str(p) for p in present if p.stat().st_mode & 0o077]
            if exposed:
                detail = "legible por otros usuarios: chmod 600 " + " ".join(exposed)
                return Check("env", "Archivo .env", Status.WARN, detail)
        return Check("env", "Archivo .env", Status.OK, "presente y excluido de Git")

    def check_kernel(self) -> Check:
        with tempfile.TemporaryDirectory(prefix="stanley-verify-") as tmp:
            with Kernel.open(Settings(home=Path(tmp))) as kernel:
                kernel.store.put("verify", "probe", {"ok": True})
                doc = kernel.store.get("verify", "probe")
                kernel.audit.append("verify.probe", "verify")
                audit_ok = kernel.audit.verify().ok
            if doc is not None and doc.data.get("ok") is True and audit_ok:
                return Check("kernel", "Núcleo (almacenamiento + auditoría)", Status.OK, "OK")
        return Check("kernel", "Núcleo (almacenamiento + auditoría)", Status.FAIL, "falló")

    def check_backend(self) -> Check:
        """Migra una BD temporal y guarda y lee un registro con los servicios del backend."""
        from stanley.backend.db import Database
        from stanley.backend.db.migrate import current_revision, head_revision, upgrade
        from stanley.backend.schemas.system import SettingWrite
        from stanley.backend.services.context import RequestContext
        from stanley.backend.services.system import SettingService

        title = "Backend (migraciones + escritura/lectura)"
        with tempfile.TemporaryDirectory(prefix="stanley-verify-db-") as tmp:
            db = Database(f"sqlite:///{(Path(tmp) / 'verify.db').as_posix()}")
            try:
                upgrade(db)
                with db.transaction() as session:
                    SettingService(session, RequestContext("verify")).put(
                        "verify.probe", SettingWrite(value={"ok": True})
                    )
                with db.transaction() as session:
                    value = SettingService(session, RequestContext("verify")).get("verify.probe")
                    stored = value.value
                revision = current_revision(db)
            finally:
                db.dispose()
        if stored == {"ok": True} and revision == head_revision():
            return Check("backend", title, Status.OK, f"esquema {revision}")
        return Check("backend", title, Status.FAIL, f"esquema {revision}, lectura {stored!r}")

    def quality_checks(self) -> list[Check]:
        commands = (
            ("ruff", "Lint (ruff)", ["ruff", "check", "."]),
            ("format", "Formato (ruff format)", ["ruff", "format", "--check", "."]),
            ("mypy", "Tipos (mypy estricto)", ["mypy"]),
            ("pytest", "Pruebas + cobertura", ["pytest", "-q", "--cov", "--cov-report=term"]),
        )
        checks: list[Check] = []
        for check_id, title, args in commands:
            start = time.perf_counter()
            result = self.runner([sys.executable, "-m", *args], self.project_dir)
            elapsed = time.perf_counter() - start
            lines = [line for line in (result.stdout + result.stderr).splitlines() if line.strip()]
            last = lines[-1].strip() if lines else ""
            status = Status.OK if result.returncode == 0 else Status.FAIL
            checks.append(Check(check_id, title, status, f"{last} ({elapsed:.1f} s)"))
        return checks

    # --- ejecución ----------------------------------------------------------------------------
    def run(self) -> list[Check]:
        checks = [
            self.check_python(),
            self.check_virtualenv(),
            self.check_dev_modules(),
            self.check_pip(),
            self.check_tools(),
            self.check_required_files(),
            self.check_git_integrity(),
            self.check_git_ignores(),
            self.check_tracked_secrets(),
            self.check_hooks(),
            self.check_env_file(),
            self.check_kernel(),
            self.check_backend(),
        ]
        if self.full:
            checks.extend(self.quality_checks())
        return checks


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def summarize(checks: Sequence[Check]) -> dict[str, int]:
    return {status.value: sum(c.status is status for c in checks) for status in Status}


def to_markdown(checks: Sequence[Check], *, title: str = "Validación del entorno") -> str:
    lines = [f"# {title}", "", "| Estado | Comprobación | Detalle |", "|---|---|---|"]
    for check in checks:
        detail = check.detail.replace("|", "\\|")
        lines.append(f"| {check.status.value} | {check.title} | {detail} |")
    totals = ", ".join(f"{k}: {v}" for k, v in summarize(checks).items())
    lines += ["", f"**Resumen:** {totals}", ""]
    return "\n".join(lines)
