"""Credenciales de los proveedores: solo desde variables de entorno ``STANLEY_*``.

* Las claves **nunca** se guardan en la configuración, la base de datos, la auditoría ni las
  respuestas de la API. La configuración solo contiene el *nombre* de la variable.
* Solo se aceptan variables con prefijo ``STANLEY_`` (p. ej. ``STANLEY_GROQ_API_KEY``). Así,
  una clave que exista en el sistema para otro programa (``OPENAI_API_KEY``…) no se usa sin que
  el usuario la autorice expresamente para STANLEY.
* El archivo ``.env`` (permisos 0600, ignorado por Git) es la forma recomendada en el equipo.
* :func:`scrub` elimina de cualquier texto las claves cargadas y los formatos de clave conocidos.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

ENV_NAME = re.compile(r"^STANLEY_[A-Z0-9_]{2,60}$")
_KEY_SHAPES = re.compile(
    # \b: la clave empieza en una palabra nueva («task_completed» no es una clave «sk_…»)
    r"\b(sk-[A-Za-z0-9_\-]{8,}|sk_(?:live|test)_[A-Za-z0-9]{8,}|gsk_[A-Za-z0-9]{8,}"
    r"|AIza[0-9A-Za-z_\-]{20,}|xai-[A-Za-z0-9]{8,}|Bearer\s+[A-Za-z0-9._\-]{8,})"
)
REDACTED = "***"


class Secret:
    """Valor secreto que no se muestra al imprimirlo ni al serializarlo."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "Secret(***)"

    __str__ = __repr__


class CredentialStore:
    def __init__(self, environ: Mapping[str, str] | None = None) -> None:
        self._environ = os.environ if environ is None else environ
        self._seen: set[str] = set()

    def get(self, env_name: str | None) -> Secret | None:
        if not env_name or not ENV_NAME.match(env_name):
            return None
        value = self._environ.get(env_name, "").strip()
        if not value:
            return None
        if len(value) >= 8:
            self._seen.add(value)
        return Secret(value)

    def configured(self, env_name: str | None) -> bool:
        return self.get(env_name) is not None

    def scrub(self, text: str) -> str:
        for value in self._seen:
            text = text.replace(value, REDACTED)
        return scrub(text)


def scrub(text: str) -> str:
    return _KEY_SHAPES.sub(REDACTED, text)
