"""Rate Limit Manager: límites conocidos, cuotas y enfriamiento con recuperación automática.

* Aplica solo límites **conocidos** (configurados por el usuario con su fuente o informados por
  el proveedor en cabeceras). No supone límites ni intenta superarlos.
* Ante ``429`` o cuota agotada pone el modelo (o el proveedor, si la cuota es de la cuenta) en
  **enfriamiento**: respeta ``Retry-After`` o, si no lo hay, espera de forma creciente.
* Cuando el enfriamiento vence, el modelo vuelve a estar disponible (recuperación automática).
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from stanley.router.config import ProviderConfig
from stanley.router.models import ErrorKind, Limits, ModelInfo, ProviderError

RATE_STEPS = (30.0, 120.0, 600.0)
QUOTA_STEPS = (3600.0, 6 * 3600.0, 24 * 3600.0)


@dataclass
class Cooldown:
    until: float
    reason: str
    strikes: int = 1


class RateLimitManager:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._cooldowns: dict[str, Cooldown] = {}
        self._minute: dict[str, deque[tuple[float, int]]] = {}
        self._lock = threading.Lock()

    # --- consulta -------------------------------------------------------------------------------
    def blocked(
        self,
        model: ModelInfo,
        provider: ProviderConfig,
        *,
        est_tokens: int,
        requests_today: int,
    ) -> str | None:
        now = self._clock()
        with self._lock:
            for scope in (f"provider:{model.provider}", f"model:{model.key}"):
                cool = self._cooldowns.get(scope)
                if cool and cool.until > now:
                    return f"En espera hasta dentro de {cool.until - now:.0f} s ({cool.reason})"
            for scope, limits in (
                (f"provider:{model.provider}", provider.limits),
                (f"model:{model.key}", model.limits),
            ):
                reason = self._over_limit(scope, limits, now, est_tokens)
                if reason:
                    return reason
        day_limit = model.limits.requests_per_day
        if day_limit is not None and requests_today >= day_limit:
            return f"Cuota diaria conocida alcanzada ({requests_today}/{day_limit} peticiones)"
        return None

    def _over_limit(self, scope: str, limits: Limits, now: float, est_tokens: int) -> str | None:
        window = self._minute.get(scope)
        if not window:
            return None
        while window and window[0][0] <= now - 60:
            window.popleft()
        rpm, tpm = limits.requests_per_minute, limits.tokens_per_minute
        if rpm is not None and len(window) >= rpm:
            return f"Límite conocido de {rpm} peticiones/minuto ({scope})"
        if tpm is not None and sum(t for _, t in window) + est_tokens > tpm:
            return f"Límite conocido de {tpm} tokens/minuto ({scope})"
        return None

    # --- registro -------------------------------------------------------------------------------
    def record(self, model: ModelInfo, tokens: int) -> None:
        now = self._clock()
        with self._lock:
            for scope in (f"provider:{model.provider}", f"model:{model.key}"):
                self._minute.setdefault(scope, deque(maxlen=10_000)).append((now, tokens))

    def on_success(self, model: ModelInfo, headers: dict[str, str]) -> None:
        with self._lock:
            self._cooldowns.pop(f"model:{model.key}", None)
        remaining = headers.get("x-ratelimit-remaining-requests") or headers.get(
            "anthropic-ratelimit-requests-remaining"
        )
        if remaining is not None and remaining.strip() == "0":
            reset = _seconds(headers.get("x-ratelimit-reset-requests")) or 60.0
            # no es un fallo: no cuenta para escalar esperas futuras (strikes=0)
            self._set(f"model:{model.key}", reset, "el proveedor indica 0 peticiones restantes", 0)

    def on_error(self, model: ModelInfo, error: ProviderError) -> float | None:
        """Aplica enfriamiento si corresponde. Devuelve los segundos de espera aplicados."""
        if error.kind is ErrorKind.RATE_LIMIT:
            return self._escalate(f"model:{model.key}", error.retry_after_s, RATE_STEPS, "429")
        if error.kind is ErrorKind.QUOTA_EXHAUSTED:
            scope = f"provider:{model.provider}"
            return self._escalate(scope, error.retry_after_s, QUOTA_STEPS, "cuota/saldo agotado")
        return None

    def _escalate(
        self, scope: str, retry_after: float | None, steps: tuple[float, ...], reason: str
    ) -> float:
        with self._lock:
            previous = self._cooldowns.get(scope)
        strikes = (previous.strikes + 1) if previous else 1
        wait = retry_after if retry_after else steps[min(strikes, len(steps)) - 1]
        self._set(scope, wait, reason, strikes)
        return wait

    def _set(self, scope: str, seconds: float, reason: str, strikes: int = 1) -> None:
        with self._lock:
            self._cooldowns[scope] = Cooldown(self._clock() + seconds, reason, strikes)

    def clear(self, scope: str) -> None:
        with self._lock:
            self._cooldowns.pop(scope, None)

    def status(self) -> list[dict[str, object]]:
        now = self._clock()
        with self._lock:
            return [
                {
                    "scope": s,
                    "seconds_left": round(c.until - now, 1),
                    "reason": c.reason,
                    "strikes": c.strikes,
                }
                for s, c in sorted(self._cooldowns.items())
                if c.until > now
            ]


def _seconds(value: str | None) -> float | None:
    """Convierte '1s', '6m0s', '2.5' en segundos (formato de cabeceras OpenAI/Groq)."""
    if not value:
        return None
    total, number = 0.0, ""
    for ch in value.strip():
        if ch.isdigit() or ch == ".":
            number += ch
            continue
        factor = {"h": 3600.0, "m": 60.0, "s": 1.0}.get(ch)
        if factor is None or not number:
            return None
        total += float(number) * factor
        number = ""
    if number:
        total += float(number)
    return total or None
