"""Configuración del núcleo.

Orden de prioridad: variables de entorno > ``config.toml`` en el directorio de STANLEY > valores
por defecto. El directorio de STANLEY contiene datos locales que **nunca** se suben al repositorio.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from stanley.kernel.errors import ConfigError

ENV_HOME = "STANLEY_HOME"
CONFIG_FILENAME = "config.toml"
_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR"})


@dataclass(frozen=True)
class Settings:
    """Rutas y opciones del núcleo."""

    home: Path
    log_level: str = "INFO"

    @property
    def audit_path(self) -> Path:
        return self.home / "audit" / "audit.jsonl"

    @property
    def db_path(self) -> Path:
        return self.home / "stanley.db"

    @property
    def workspaces_dir(self) -> Path:
        return self.home / "workspaces"

    @classmethod
    def load(cls, env: Mapping[str, str] | None = None) -> Settings:
        environ = os.environ if env is None else env
        raw_home = environ.get(ENV_HOME)
        home = Path(raw_home).expanduser() if raw_home else Path.home() / ".stanley"
        file_values = _read_config_file(home / CONFIG_FILENAME)
        log_level = str(environ.get("STANLEY_LOG_LEVEL") or file_values.get("log_level", "INFO"))
        log_level = log_level.upper()
        if log_level not in _LOG_LEVELS:
            raise ConfigError(
                f"log_level inválido: {log_level!r}. Valores: {', '.join(sorted(_LOG_LEVELS))}"
            )
        return cls(home=home.resolve(), log_level=log_level)

    def ensure_dirs(self) -> None:
        from stanley.kernel.fs import secure_dir

        for directory in (self.home, self.audit_path.parent, self.workspaces_dir):
            directory.mkdir(parents=True, exist_ok=True)
            secure_dir(directory)  # 0700 en POSIX: la auditoría y las BD no son de otros usuarios


def _read_config_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"No se pudo leer {path}: {exc}") from exc
    section = data.get("kernel", {})
    if not isinstance(section, dict):
        raise ConfigError(f"La sección [kernel] de {path} debe ser una tabla")
    return section
