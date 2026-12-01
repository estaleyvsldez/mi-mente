"""Cost Manager: costo estimado/real de cada llamada y control de presupuesto.

* Costo **real**: el que informa el proveedor en la respuesta (p. ej. OpenRouter ``usage.cost``).
* Costo **estimado**: tokens × precio conocido (del proveedor o declarado por el usuario).
* Sin precio conocido el costo es ``desconocido``: no se inventa. Con ``unknown_price = block``
  (por defecto) esos modelos no se usan salvo que sean locales o gratuitos con fuente.
* Antes de cada llamada se comprueba el presupuesto diario y mensual con el costo máximo posible
  (entrada estimada + ``max_tokens`` de salida). Al alcanzarlo: ``stop`` (se detiene) o ``ask``
  (se pide autorización; solo una persona puede ampliar el presupuesto, una vez y para ese
  periodo).
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from stanley.kernel.ids import utc_now
from stanley.router.config import RouterConfig
from stanley.router.models import ModelInfo
from stanley.router.usage import UsageTracker

AI_ACTORS = frozenset({"ai", "model", "stanley-ai", "core"})


@dataclass(frozen=True)
class CostEstimate:
    usd: float | None
    kind: str  # real | estimado | gratuito | local | desconocido


@dataclass(frozen=True)
class BudgetCheck:
    allowed: bool
    needs_approval: bool
    reason: str
    detail: dict[str, Any] = field(default_factory=dict)


class BudgetApprovalForbidden(PermissionError):
    pass


def estimate(model: ModelInfo, input_tokens: int, output_tokens: int) -> CostEstimate:
    if model.local:
        return CostEstimate(0.0, "local")
    if model.pricing is not None:
        usd = (
            input_tokens * model.pricing.input_per_mtok
            + output_tokens * model.pricing.output_per_mtok
        ) / 1_000_000
        return CostEstimate(round(usd, 8), "gratuito" if usd == 0 and model.free else "estimado")
    if model.free:
        return CostEstimate(0.0, "gratuito")
    return CostEstimate(None, "desconocido")


class CostManager:
    def __init__(self, usage: UsageTracker, config: Callable[[], RouterConfig]) -> None:
        self._usage = usage
        self._config = config
        self._extra: dict[str, float] = {}  # periodo -> USD extra aprobados por una persona
        self._lock = threading.Lock()

    def final(
        self, model: ModelInfo, input_tokens: int, output_tokens: int, reported: float | None
    ) -> CostEstimate:
        if reported is not None:
            return CostEstimate(round(reported, 8), "real")
        return estimate(model, input_tokens, output_tokens)

    def status(self) -> dict[str, Any]:
        budget = self._config().budget
        now = utc_now()
        day, month = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
        spent_day, spent_month = self._usage.spent("day", day), self._usage.spent("month", month)

        def remaining(limit: float | None, spent: float, period: str) -> float | None:
            if limit is None:
                return None
            return round(limit + self._extra.get(period, 0.0) - spent, 6)

        return {
            "day": day,
            "month": month,
            "spent_day_usd": round(spent_day, 6),
            "spent_month_usd": round(spent_month, 6),
            "daily_limit_usd": budget.daily_usd,
            "monthly_limit_usd": budget.monthly_usd,
            "extra_approved_usd": {k: v for k, v in self._extra.items() if k in {day, month}},
            "remaining_day_usd": remaining(budget.daily_usd, spent_day, day),
            "remaining_month_usd": remaining(budget.monthly_usd, spent_month, month),
            "on_limit": budget.on_limit,
            "unknown_price": budget.unknown_price,
            "note": (
                "Incluye costos reales y estimados; las llamadas de costo desconocido no suman."
            ),
        }

    def check(self, model: ModelInfo, input_tokens: int, max_output: int) -> BudgetCheck:
        cost = estimate(model, input_tokens, max_output)
        budget = self._config().budget
        if cost.kind == "desconocido":
            if budget.unknown_price == "block":
                return BudgetCheck(
                    False,
                    False,
                    "Precio desconocido: con unknown_price=block no se usa (declara el precio "
                    "con su fuente o cambia la política)",
                )
            return BudgetCheck(True, False, "Precio desconocido permitido por la configuración")
        status = self.status()
        worst = cost.usd or 0.0
        for period in ("day", "month"):
            left = status[f"remaining_{period}_usd"]
            if left is not None and worst > 0 and worst > left:
                reason = (
                    f"Presupuesto {'diario' if period == 'day' else 'mensual'} insuficiente: "
                    f"quedan {max(left, 0):.6f} USD y la llamada puede costar hasta {worst:.6f} USD"
                )
                ask = budget.on_limit == "ask"
                return BudgetCheck(False, ask, reason, {"max_cost_usd": worst, **status})
        return BudgetCheck(True, False, f"Costo máximo {worst:.6f} USD ({cost.kind})")

    def approve_extra(
        self, *, approved_by: str, extra_usd: float, period: str = "day"
    ) -> dict[str, Any]:
        """Amplía el presupuesto del periodo actual. Solo una persona; nunca una IA."""
        if approved_by.strip().lower() in AI_ACTORS:
            raise BudgetApprovalForbidden("Una IA no puede ampliar el presupuesto")
        if not 0 < extra_usd <= 100:
            raise ValueError("La ampliación debe estar entre 0 y 100 USD")
        now = utc_now()
        key = now.strftime("%Y-%m-%d") if period == "day" else now.strftime("%Y-%m")
        with self._lock:
            self._extra[key] = self._extra.get(key, 0.0) + extra_usd
        return {"period": key, "extra_usd": self._extra[key], "approved_by": approved_by}
