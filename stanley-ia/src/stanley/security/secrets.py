"""Secrets Manager: claves, tokens, contraseñas y credenciales de servicios.

* **Origen:** variables de entorno ``STANLEY_*`` (o el archivo ``.env`` con permisos 0600, que
  carga el núcleo). Nunca la base de datos, la configuración ni el código fuente.
* **Inventario sin valores:** :meth:`SecretsManager.inventory` dice qué secretos hay
  configurados, nunca su contenido.
* **Ocultación global:** :meth:`SecretsManager.redact` sustituye por ``***`` los valores
  registrados y los formatos de clave conocidos. Se aplica a:

  - los registros (``logging``), con :meth:`install_logging_redaction`;
  - las respuestas de la API (Output Validator, en el middleware);
  - la auditoría de seguridad y los mensajes de error;
  - la salida de los comandos del Computer Engine.

Las contraseñas de los usuarios no pasan por aquí: se guardan solo como *hash* scrypt
(:mod:`stanley.security.auth`).
"""

from __future__ import annotations

import logging
import os
import re
import threading
from collections.abc import Mapping
from typing import Any

from stanley.kernel.audit import redact as redact_keys
from stanley.router.secrets import scrub as scrub_key_shapes
from stanley.security.threats import SECRET_SHAPES

REDACTED = "***"
SENSITIVE_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|PASS|CREDENTIAL|PRIVATE)", re.I)
_ASSIGNMENT = re.compile(
    r"(?i)\b([\w-]*(password|passwd|secret|token|api[_-]?key|contraseña)[\w-]*)"
    r"(\s*[=:]\s*)(['\"]?)([^\s'\"]{4,})(['\"]?)"
)
MIN_SECRET_LEN = 8


def _mask_assignment(m: re.Match[str]) -> str:
    return f"{m.group(1)}{m.group(3)}{m.group(4)}{REDACTED}{m.group(6)}"


class SecretsManager:
    def __init__(self, environ: Mapping[str, str] | None = None) -> None:
        self._environ = os.environ if environ is None else environ
        self._values: set[str] = set()
        self._lock = threading.Lock()
        self.reload()

    def reload(self) -> None:
        """Registra los valores de las variables sensibles ``STANLEY_*`` para poder ocultarlos."""
        for name, value in self._environ.items():
            if name.startswith("STANLEY_") and SENSITIVE_NAME.search(name):
                self.register(value)

    def register(self, value: str | None) -> None:
        if value and len(value.strip()) >= MIN_SECRET_LEN:
            with self._lock:
                self._values.add(value.strip())

    def get(self, name: str) -> str | None:
        """Lee un secreto ``STANLEY_*`` (y lo registra para ocultarlo en cualquier salida)."""
        if not name.startswith("STANLEY_"):
            return None
        value = self._environ.get(name, "").strip() or None
        self.register(value)
        return value

    def inventory(self) -> list[dict[str, Any]]:
        return [
            {"name": name, "configured": bool(value.strip())}
            for name, value in sorted(self._environ.items())
            if name.startswith("STANLEY_") and SENSITIVE_NAME.search(name)
        ]

    def redact(self, text: str) -> str:
        if not text:
            return text
        with self._lock:
            values = sorted(self._values, key=len, reverse=True)
        for value in values:
            text = text.replace(value, REDACTED)
        text = SECRET_SHAPES.sub(REDACTED, scrub_key_shapes(text))
        return _ASSIGNMENT.sub(_mask_assignment, text)

    def contains_secret(self, text: str) -> bool:
        return self.redact(text) != text

    def redact_value(self, value: Any) -> Any:
        """Oculta secretos en estructuras (claves con nombre de secreto y valores conocidos)."""
        value = redact_keys(value)
        if isinstance(value, str):
            return self.redact(value)
        if isinstance(value, Mapping):
            return {k: self.redact_value(v) for k, v in value.items()}
        if isinstance(value, list | tuple):
            return [self.redact_value(v) for v in value]
        return value


_installed: SecretsManager | None = None
_factory_lock = threading.Lock()


def install_logging_redaction(manager: SecretsManager) -> None:
    """Oculta secretos en **todos** los registros del proceso (idempotente)."""
    global _installed
    with _factory_lock:
        if _installed is not None:
            _installed = manager
            return
        _installed = manager
        previous = logging.getLogRecordFactory()

        def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
            record = previous(*args, **kwargs)
            current = _installed
            if current is not None:
                try:
                    message = record.getMessage()
                except Exception:  # un registro mal formado no debe romper nada
                    return record
                clean = current.redact(message)
                if clean != message:
                    record.msg, record.args = clean, None
            return record

        logging.setLogRecordFactory(factory)
