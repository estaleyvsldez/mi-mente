"""Fallback Manager: qué hacer ante cada error, siempre con límites.

* ``retry``: el mismo modelo, tras una espera acotada (rate limit corto, error temporal, timeout).
* ``switch``: otro modelo compatible (cuota agotada, autenticación, caída, modelo descontinuado,
  respuesta incompatible, contexto que no cabe, petición rechazada).
* ``stop``: se agotaron los reintentos o los cambios permitidos, o el fallback está desactivado.

Nunca hay reintentos infinitos: ``max_retries_same_model`` y ``max_switches`` lo limitan.
"""

from __future__ import annotations

from dataclasses import dataclass

from stanley.router.config import FallbackConfig
from stanley.router.models import ErrorKind, ProviderError

RETRYABLE = {ErrorKind.TEMPORARY, ErrorKind.TIMEOUT, ErrorKind.RATE_LIMIT}


@dataclass(frozen=True)
class FallbackDecision:
    action: str  # retry | switch | stop
    wait_s: float
    reason: str


def decide(
    error: ProviderError, *, retries_done: int, switches_done: int, config: FallbackConfig
) -> FallbackDecision:
    label = error.kind.value
    if error.kind in RETRYABLE and retries_done < config.max_retries_same_model:
        wait = error.retry_after_s if error.retry_after_s is not None else 2.0**retries_done
        if wait <= config.max_wait_s:
            return FallbackDecision("retry", wait, f"{label}: reintento tras {wait:g} s")
    if not config.enabled:
        return FallbackDecision("stop", 0, f"{label}: el fallback está desactivado")
    if switches_done >= config.max_switches:
        return FallbackDecision("stop", 0, f"{label}: alcanzado el máximo de cambios de modelo")
    return FallbackDecision("switch", 0, f"{label}: se cambia a otro modelo compatible")
