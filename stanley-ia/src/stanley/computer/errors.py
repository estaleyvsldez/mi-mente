"""Error Handler: clasifica los fallos y decide si se puede recuperar.

* ``retryable``: tiempo agotado, puerto ocupado, error de red local transitorio → se reintenta
  (hasta ``retries`` del paso), a veces con una corrección automática **determinista** (p. ej.
  elegir otro puerto libre).
* ``needs_model``: el fallo exige entender o reescribir código (pruebas que fallan, error de
  sintaxis). Sin un proveedor de modelos conectado **no se inventa una corrección**: la tarea
  falla y lo explica.
* ``denied``: rechazado por seguridad o permisos (no se reintenta).
* ``fatal``: el resto.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class ActionError(Exception):
    def __init__(
        self, message: str, *, kind: str = "fatal", data: Mapping[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.data = dict(data or {})


class ApprovalNeeded(Exception):  # pausa a la espera de una persona (no es un fallo)
    def __init__(self, level: int, reason: str) -> None:
        super().__init__(reason)
        self.level = level
        self.reason = reason


@dataclass(frozen=True)
class Diagnosis:
    kind: str
    retry: bool
    advice: str


_PORT = re.compile(r"address already in use|errno 98|errno 10048|winerror 10048", re.I)
_TESTS = re.compile(r"(FAILED|AssertionError|Traceback|SyntaxError|ImportError|ModuleNotFound)")


def diagnose(error: ActionError | Exception) -> Diagnosis:
    kind = getattr(error, "kind", "fatal")
    text = str(error)
    if kind == "denied":
        return Diagnosis("denied", False, "Revisa los permisos o pide autorización")
    if kind == "timeout":
        return Diagnosis("timeout", True, "Se reintenta; si persiste, aumenta el tiempo límite")
    if _PORT.search(text) or kind == "port_in_use":
        return Diagnosis("port_in_use", True, "Se elige otro puerto libre y se reintenta")
    if kind == "code" or _TESTS.search(text):
        return Diagnosis(
            "needs_model",
            False,
            "Corregir el código requiere un modelo (Model Router sin proveedores conectados): "
            "revisa la salida y corrige el archivo, o conecta un proveedor",
        )
    if kind == "transient":
        return Diagnosis("transient", True, "Error transitorio: se reintenta")
    return Diagnosis("fatal", False, "Error no recuperable automáticamente")
