"""Acceso seguro a archivos de una misión.

* **Escritura:** solo dentro del espacio de trabajo de la misión
  (``STANLEY_HOME/workspaces/missions/<id>``).
* **Lectura:** el espacio de trabajo y las rutas que el usuario indicó al crear la misión.
* **Nunca:** claves SSH o GPG, archivos ``.env``, el resto de ``STANLEY_HOME`` (bases de datos,
  auditoría) ni archivos del sistema con credenciales. Se resuelven los enlaces simbólicos antes
  de comprobar la contención.
"""

from __future__ import annotations

from pathlib import Path

DENY_PARTS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".git-credentials"}
DENY_NAMES = {
    ".env",
    ".env.local",
    "shadow",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    ".netrc",
    ".pgpass",
}
MAX_READ = 1_000_000


class WorkspaceError(PermissionError):
    pass


class Workspace:
    def __init__(self, root: Path, *, readable: list[Path], stanley_home: Path) -> None:
        self.root = root.resolve()
        self.readable = [p.resolve() for p in readable]
        self.stanley_home = stanley_home.resolve()

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def _denied(self, path: Path) -> str | None:
        if any(part in DENY_PARTS for part in path.parts) or path.name in DENY_NAMES:
            return "ruta protegida (credenciales o configuración privada)"
        if path.is_relative_to(self.stanley_home) and not path.is_relative_to(self.root):
            return "datos internos de STANLEY"
        return None

    def resolve_read(self, raw: str) -> Path:
        candidate = Path(raw)
        path = (candidate if candidate.is_absolute() else self.root / candidate).resolve()
        reason = self._denied(path)
        if reason:
            raise WorkspaceError(f"Lectura denegada: {reason}")
        if not any(path.is_relative_to(r) for r in [self.root, *self.readable]):
            raise WorkspaceError(
                "Lectura denegada: la ruta no está en el espacio de la misión ni entre las rutas "
                "que autorizaste al crearla"
            )
        return path

    def resolve_write(self, raw: str) -> Path:
        if Path(raw).is_absolute():
            raise WorkspaceError("Escritura denegada: usa rutas relativas al espacio de la misión")
        path = (self.root / raw).resolve()
        if not path.is_relative_to(self.root) or self._denied(path):
            raise WorkspaceError("Escritura denegada: fuera del espacio de trabajo de la misión")
        return path

    def read_text(self, raw: str) -> tuple[Path, str]:
        path = self.resolve_read(raw)
        if not path.is_file():
            raise FileNotFoundError(f"No existe el archivo: {raw}")
        if path.stat().st_size > MAX_READ:
            raise WorkspaceError(f"Archivo demasiado grande (> {MAX_READ // 1000} KB): {raw}")
        return path, path.read_text(encoding="utf-8", errors="replace")

    def files(
        self, raw: str | None = None, *, suffixes: tuple[str, ...] = (), limit: int = 2000
    ) -> list[Path]:
        base = self.resolve_read(raw) if raw else self.root
        if base.is_file():
            return [base]
        found: list[Path] = []
        for path in sorted(base.rglob("*")):
            if len(found) >= limit:
                break
            if any(
                p in {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache"}
                for p in path.parts
            ):
                continue
            if (
                path.is_file()
                and not self._denied(path)
                and (not suffixes or path.suffix in suffixes)
            ):
                found.append(path)
        return found
