"""Error Recovery: autocorrección CONTROLADA.

Ante un fallo: identifica el error, analiza su causa, decide si es recuperable, propone una
solución, reintenta solo si está permitido y registra el incidente. Límites estrictos: intentos por
paso, tiempo total de la misión y pausas crecientes. Nunca hay bucles infinitos y nunca se
modifican archivos para «arreglar» un error.
"""

from __future__ import annotations

from dataclasses import dataclass

from stanley.core.modules import ModuleUnavailable
from stanley.core.tools import ToolError, ToolTimeout


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_s: float = 0.1
    max_delay_s: float = 1.0
    mission_budget_s: float = 120.0

    def delay(self, attempt: int) -> float:
        return float(min(self.max_delay_s, self.base_delay_s * 2 ** (attempt - 1)))


@dataclass(frozen=True)
class Incident:
    error: str
    cause: str
    recoverable: bool
    proposal: str


TRANSIENT_NAMES = {"DatabaseUnavailableError", "OperationalError"}


def classify(exc: BaseException) -> Incident:
    name = type(exc).__name__
    message = f"{name}: {exc}"
    if isinstance(exc, ToolTimeout | TimeoutError):
        return Incident(
            message, "La herramienta tardó más de su límite", True, "Reintentar tras una pausa"
        )
    if isinstance(exc, ConnectionError) or name in TRANSIENT_NAMES:
        return Incident(
            message, "Recurso temporalmente no disponible", True, "Reintentar tras una pausa"
        )
    if isinstance(exc, ModuleUnavailable):
        return Incident(
            message,
            "El módulo necesario no está implementado o registrado",
            False,
            "No se puede ejecutar: requiere implementar el módulo",
        )
    if isinstance(exc, ToolError | ValueError | LookupError | PermissionError):
        return Incident(
            message,
            "Datos, parámetros o permisos incorrectos",
            False,
            "Corregir la instrucción o los datos; reintentar no lo arreglaría",
        )
    return Incident(
        message,
        "Error inesperado",
        False,
        "Revisar el registro del incidente; no se reintenta a ciegas",
    )
