"""Health Monitor: estado y disponibilidad de cada proveedor.

* Comprobación **activa** sin consumir tokens: el listado de modelos (o ``/api/version`` en
  Ollama), como máximo una vez por minuto salvo que se fuerce.
* Comprobación **pasiva**: cada llamada real actualiza el estado.
* Cortacircuitos: tras 3 fallos seguidos de disponibilidad (caída, error temporal, timeout) el
  proveedor queda ``unavailable`` durante un tiempo creciente (60 s → 15 min); al vencer pasa a
  ``degraded`` y se le permite un intento. Un error de autenticación lo deja en ``auth_error``
  hasta que una comprobación tenga éxito.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from stanley.kernel.ids import utc_now
from stanley.router.models import ErrorKind, ProviderError
from stanley.router.providers.base import ProviderAdapter
from stanley.router.store import RouterDB

AVAILABILITY_ERRORS = {ErrorKind.PROVIDER_DOWN, ErrorKind.TEMPORARY, ErrorKind.TIMEOUT}
MIN_INTERVAL_S = 60.0


@dataclass
class ProviderHealth:
    status: str = "unknown"  # unknown|available|degraded|unavailable|auth_error|not_configured
    last_check: str | None = None
    last_ok: str | None = None
    latency_ms: float | None = None
    consecutive_failures: int = 0
    open_until: float = 0.0
    last_error: str = ""
    checked_at: float = 0.0


class HealthMonitor:
    def __init__(self, db: RouterDB, clock: Callable[[], float] = time.time) -> None:
        self._db = db
        self._clock = clock
        self._state: dict[str, ProviderHealth] = {}
        self._lock = threading.Lock()

    def get(self, provider: str) -> ProviderHealth:
        with self._lock:
            return self._state.setdefault(provider, ProviderHealth())

    def usable(self, provider: str) -> tuple[bool, str]:
        state = self.get(provider)
        now = self._clock()
        if state.status == "auth_error":
            return False, f"error de autenticación ({state.last_error[:80]})"
        if state.status == "unavailable":
            if state.open_until > now:
                return False, f"no disponible durante {state.open_until - now:.0f} s más"
            state.status = "degraded"  # medio abierto: se permite un intento
        return True, state.status

    def check(self, adapter: ProviderAdapter, *, force: bool = False) -> ProviderHealth:
        state = self.get(adapter.name)
        if not force and self._clock() - state.checked_at < MIN_INTERVAL_S:
            return state
        result = adapter.health()
        state.checked_at = self._clock()
        if result.ok:
            self.success(adapter.name, result.latency_ms, active=True)
        else:
            error = result.error or ProviderError(ErrorKind.PROVIDER_DOWN, result.detail)
            self.failure(adapter.name, error, active=True)
        return state

    def success(self, provider: str, latency_ms: float, *, active: bool = False) -> None:
        state = self.get(provider)
        now = utc_now().isoformat()
        state.status, state.last_check, state.last_ok = "available", now, now
        state.latency_ms, state.consecutive_failures, state.last_error = latency_ms, 0, ""
        self._event(provider, ok=True, latency_ms=latency_ms, kind="", active=active)

    def failure(self, provider: str, error: ProviderError, *, active: bool = False) -> None:
        state = self.get(provider)
        state.last_check = utc_now().isoformat()
        state.last_error = str(error)[:300]
        if error.kind is ErrorKind.NOT_CONFIGURED:
            state.status = "not_configured"
        elif error.kind is ErrorKind.AUTH:
            state.status = "auth_error"
        elif error.kind in AVAILABILITY_ERRORS:
            state.consecutive_failures += 1
            if state.consecutive_failures >= 3:
                exponent = state.consecutive_failures - 3
                state.open_until = self._clock() + min(60.0 * 2**exponent, 900.0)
                state.status = "unavailable"
            else:
                state.status = "degraded"
        self._event(
            provider,
            ok=False,
            latency_ms=None,
            kind=error.kind.value,
            active=active,
            detail=state.last_error,
        )

    def _event(
        self,
        provider: str,
        *,
        ok: bool,
        latency_ms: float | None,
        kind: str,
        active: bool,
        detail: str = "",
    ) -> None:
        self._db.execute(
            "INSERT INTO health_events(ts, provider, ok, latency_ms, kind, detail) "
            "VALUES(?,?,?,?,?,?)",
            (
                utc_now().isoformat(),
                provider,
                int(ok),
                latency_ms,
                kind or ("comprobación" if active else "llamada"),
                detail[:300],
            ),
        )

    def snapshot(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            items = dict(self._state)
        return {
            name: {
                "status": s.status,
                "last_check": s.last_check,
                "last_ok": s.last_ok,
                "latency_ms": None if s.latency_ms is None else round(s.latency_ms, 1),
                "consecutive_failures": s.consecutive_failures,
                "last_error": s.last_error,
            }
            for name, s in items.items()
        }

    def history(self, provider: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        limit = min(max(limit, 1), 500)
        if provider:
            rows = self._db.query(
                "SELECT * FROM health_events WHERE provider = ? ORDER BY id DESC LIMIT ?",
                (provider, limit),
            )
        else:
            rows = self._db.query("SELECT * FROM health_events ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]
