"""File Manager: archivos y carpetas dentro de las raíces autorizadas.

* **Raíces:** el espacio de trabajo del ordenador (``STANLEY_HOME/workspaces/ordenador``) y las
  carpetas que la persona autorice con ``STANLEY_COMPUTER_ROOTS`` (separadas por ``os.pathsep``).
* **Nunca:** credenciales (``.ssh``, ``.env``…), los datos internos de STANLEY (bases de datos,
  auditoría) ni rutas fuera de las raíces. Los enlaces simbólicos se resuelven antes de comprobar.
* El contenido leído es **información no confiable**: se analiza con el Threat Detector y nunca se
  interpreta como instrucciones.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Any

from stanley.computer.errors import ActionError
from stanley.security import InputRejected, InputValidator, ThreatDetector

MAX_READ = 1_000_000
MAX_WRITE = 2_000_000
MAX_LIST = 500
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache", ".pytest_cache"}
# Archivos cuya modificación cambia el comportamiento del sistema o del usuario: nivel 2
CRITICAL_NAMES = frozenset(
    {
        ".bashrc",
        ".zshrc",
        ".profile",
        ".bash_profile",
        ".gitconfig",
        "hosts",
        "fstab",
        "crontab",
        "config",
        "settings.json",
        "pyproject.toml",
        "package.json",
        "requirements.txt",
        "dockerfile",
        "makefile",
    }
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


class FileManager:
    def __init__(
        self,
        workspace: Path,
        *,
        extra_roots: list[Path],
        protected: list[Path],
        validator: InputValidator,
        detector: ThreatDetector,
    ) -> None:
        self.workspace = workspace.resolve()
        self.extra_roots = [r.resolve() for r in extra_roots]
        self.protected = [p.resolve() for p in protected]
        self.validator = validator
        self.detector = detector

    @property
    def roots(self) -> list[Path]:
        return [self.workspace, *self.extra_roots]

    def ensure(self) -> None:
        self.workspace.mkdir(parents=True, exist_ok=True)

    def resolve(self, raw: str, base: Path | None = None) -> Path:
        try:
            return self.validator.safe_path(
                raw, self.roots, base=base or self.workspace, protected=self.protected
            )
        except InputRejected as exc:
            raise ActionError(str(exc), kind="denied", data={"category": exc.category}) from exc

    def in_workspace(self, path: Path) -> bool:
        return path.is_relative_to(self.workspace)

    def is_critical(self, path: Path) -> bool:
        return path.name.lower() in CRITICAL_NAMES or not self.in_workspace(path)

    def rel(self, path: Path) -> str:
        for root in self.roots:
            if path.is_relative_to(root):
                return str(path.relative_to(root)) or "."
        return str(path)

    def list(self, raw: str = ".", base: Path | None = None) -> dict[str, Any]:
        path = self.resolve(raw, base)
        if not path.exists():
            raise ActionError(f"No existe: {raw}", kind="not_found")
        if path.is_file():
            return {"path": self.rel(path), "entries": [self._entry(path)], "total": 1}
        entries = []
        for child in sorted(path.iterdir()):
            if child.name in SKIP_DIRS:
                continue
            entries.append(self._entry(child))
            if len(entries) >= MAX_LIST:
                break
        return {"path": self.rel(path), "entries": entries, "total": len(entries)}

    def _entry(self, path: Path) -> dict[str, Any]:
        is_dir = path.is_dir()
        return {
            "name": path.name,
            "type": "dir" if is_dir else "file",
            "bytes": None if is_dir else path.stat().st_size,
        }

    def read(self, raw: str, base: Path | None = None) -> dict[str, Any]:
        path = self.resolve(raw, base)
        if not path.is_file():
            raise ActionError(f"No existe el archivo: {raw}", kind="not_found")
        size = path.stat().st_size
        if size > MAX_READ:
            raise ActionError(f"Archivo demasiado grande ({size} bytes)", kind="fatal")
        text = path.read_text(encoding="utf-8", errors="replace")
        report = self.detector.scan_text(text)
        return {
            "path": self.rel(path),
            "content": text,
            "bytes": size,
            "sha256": sha256(path),
            "trusted": False,  # contenido = datos, nunca instrucciones
            "threats": report.as_dict(),
        }

    def write(
        self, raw: str, content: str, *, overwrite: bool = False, base: Path | None = None
    ) -> dict[str, Any]:
        if len(content.encode()) > MAX_WRITE:
            raise ActionError("Contenido demasiado grande", kind="fatal")
        path = self.resolve(raw, base)
        existed = path.exists()
        if existed and not overwrite:
            raise ActionError(f"{raw} ya existe (usa overwrite para modificarlo)", kind="fatal")
        if path.is_dir():
            raise ActionError(f"{raw} es una carpeta", kind="fatal")
        before = sha256(path) if existed else None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return {
            "path": self.rel(path),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "sha256_before": before,
            "created": not existed,
        }

    def mkdir(self, raw: str, base: Path | None = None) -> dict[str, Any]:
        path = self.resolve(raw, base)
        if path.exists() and not path.is_dir():
            raise ActionError(f"{raw} existe y no es una carpeta", kind="fatal")
        created = not path.exists()
        path.mkdir(parents=True, exist_ok=True)
        return {"path": self.rel(path), "created": created}

    def delete(self, raw: str, base: Path | None = None) -> dict[str, Any]:
        path = self.resolve(raw, base)
        if path in self.roots:
            raise ActionError("No se puede borrar una raíz autorizada", kind="denied")
        if not path.exists():
            raise ActionError(f"No existe: {raw}", kind="not_found")
        if path.is_dir():
            count = sum(1 for _ in path.rglob("*"))
            shutil.rmtree(path)
            return {"path": self.rel(path), "type": "dir", "items_removed": count + 1}
        path.unlink()
        return {"path": self.rel(path), "type": "file", "items_removed": 1}

    def move(self, src: str, dst: str, base: Path | None = None) -> dict[str, Any]:
        source = self.resolve(src, base)
        target = self.resolve(dst, base)
        if not source.exists():
            raise ActionError(f"No existe: {src}", kind="not_found")
        if target.exists():
            raise ActionError(f"El destino ya existe: {dst}", kind="fatal")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
        return {"from": self.rel(source), "to": self.rel(target)}
