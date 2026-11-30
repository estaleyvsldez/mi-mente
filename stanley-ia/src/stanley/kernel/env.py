"""Carga de archivos ``.env`` sin dependencias externas.

Reglas de seguridad:

* **Nunca sobrescribe** variables que ya existen en el entorno real (salvo ``override=True``).
* No interpola variables ni ejecuta nada: solo ``CLAVE=valor``.
* Devuelve los **nombres** de las variables cargadas, nunca sus valores (para poder registrarlos
  sin filtrar secretos).
* Los ``.env`` están excluidos de Git en todo el repositorio; ``.env.example`` es la plantilla.
"""

from __future__ import annotations

import os
import re
from collections.abc import MutableMapping
from pathlib import Path

from stanley.kernel.errors import ConfigError

ENV_FILE_VARIABLE = "STANLEY_ENV_FILE"
_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_dotenv(text: str, *, source: str = ".env") -> dict[str, str]:
    values: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        line = line.removeprefix("export ").strip()
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or not _KEY.fullmatch(key):
            raise ConfigError(f"{source}:{number}: línea inválida (se espera CLAVE=valor)")
        values[key] = _clean_value(value.strip())
    return values


def _clean_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    # Comentario al final solo si va precedido de espacio: CLAVE=valor  # comentario
    return re.split(r"\s+#", value, maxsplit=1)[0].strip()


def load_dotenv(
    path: Path,
    environ: MutableMapping[str, str] | None = None,
    *,
    override: bool = False,
) -> list[str]:
    """Carga ``path`` en ``environ`` (por defecto ``os.environ``). Devuelve las claves cargadas."""
    target = os.environ if environ is None else environ
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ConfigError(f"No se pudo leer {path}: {exc}") from exc
    loaded: list[str] = []
    for key, value in parse_dotenv(text, source=str(path)).items():
        if key in target and not override:
            continue
        target[key] = value
        loaded.append(key)
    return loaded


def default_env_file(environ: MutableMapping[str, str] | None = None) -> Path:
    """``STANLEY_ENV_FILE`` si está definida; si no, ``.env`` en el directorio actual."""
    source = os.environ if environ is None else environ
    return Path(source.get(ENV_FILE_VARIABLE, ".env")).expanduser()
