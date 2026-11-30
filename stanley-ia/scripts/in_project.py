"""Ejecuta ``python -m <herramienta> [args]`` con stanley-ia/ como directorio de trabajo.

Lo usan los hooks de pre-commit (que se ejecutan desde la raíz del repositorio) para que mypy y
pytest lean la configuración de ``stanley-ia/pyproject.toml``. Funciona igual en Windows y Linux.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]


def main(argv: list[str]) -> int:
    if not argv:
        print("uso: python scripts/in_project.py <modulo> [argumentos]", file=sys.stderr)
        return 2
    command = [sys.executable, "-m", *argv]
    return subprocess.run(command, cwd=PROJECT_DIR, check=False).returncode  # noqa: S603


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
