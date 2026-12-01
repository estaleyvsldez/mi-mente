"""Risk Management Engine: tamaño de posición, límites y control previo de cada orden.

Una orden que supere un límite se **bloquea** y se dice qué límite y por cuánto. Los límites
los configura una persona con permiso de administración, nunca una IA.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from stanley.quant.instruments import InstrumentSpec


class RiskLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_equity: float = Field(default=100_000.0, gt=0)
    max_risk_per_trade_pct: float = Field(default=1.0, gt=0, le=100)
    max_daily_loss: float = Field(default=2_000.0, gt=0)
    max_open_positions: int = Field(default=3, ge=1, le=100)
    max_quantity_per_instrument: float = Field(default=10.0, gt=0)
    max_aggregate_risk_pct: float = Field(default=3.0, gt=0, le=100)
    require_stop: bool = True
    min_risk_reward: float | None = Field(default=None, ge=0)


def position_size(
    *,
    equity: float,
    risk_pct: float,
    entry: float,
    stop: float,
    instrument: InstrumentSpec,
    lot_step: float = 1.0,
) -> dict[str, Any]:
    """Tamaño máximo para arriesgar ``risk_pct`` % del capital entre la entrada y el stop."""
    distance = abs(entry - stop)
    if distance <= 0:
        raise ValueError("La entrada y el stop no pueden coincidir")
    budget = equity * risk_pct / 100
    per_unit = distance * instrument.point_value
    quantity = math.floor(budget / per_unit / lot_step) * lot_step
    return {
        "quantity": quantity,
        "risk_budget": budget,
        "risk_per_unit": per_unit,
        "actual_risk": quantity * per_unit,
        "stop_distance": distance,
        "stop_ticks": round(distance / instrument.tick_size, 4),
        "note": "" if quantity > 0 else "El riesgo por unidad supera el presupuesto: 0 lotes",
    }


def risk_reward(entry: float, stop: float, target: float) -> float | None:
    risk = abs(entry - stop)
    return abs(target - entry) / risk if risk else None


def check_order(
    order: dict[str, Any],
    instrument: InstrumentSpec,
    limits: RiskLimits,
    *,
    open_positions: list[dict[str, Any]],
    realized_today: float,
) -> dict[str, Any]:
    """Control previo. ``order``: side, quantity, price (referencia), stop_loss, take_profit."""
    violations: list[str] = []
    price, qty, stop = order["price"], order["quantity"], order.get("stop_loss")
    target = order.get("take_profit")
    risk = abs(price - stop) * qty * instrument.point_value if stop is not None else None
    if stop is None and limits.require_stop:
        violations.append("La orden no tiene stop y los límites lo exigen")
    if stop is not None and (stop >= price if order["side"] == "buy" else stop <= price):
        violations.append("El stop está del lado equivocado del precio")
    if risk is not None:
        max_risk = limits.account_equity * limits.max_risk_per_trade_pct / 100
        if risk > max_risk:
            violations.append(f"Riesgo {risk:.2f} > máximo por operación {max_risk:.2f}")
    open_risk = sum(p.get("risk") or 0.0 for p in open_positions)
    aggregate_max = limits.account_equity * limits.max_aggregate_risk_pct / 100
    if risk is not None and open_risk + risk > aggregate_max:
        violations.append(f"Riesgo agregado {open_risk + risk:.2f} > máximo {aggregate_max:.2f}")
    if len(open_positions) >= limits.max_open_positions:
        violations.append(f"Ya hay {len(open_positions)} posiciones abiertas (máximo "
                          f"{limits.max_open_positions})")  # fmt: skip
    same = sum(abs(p["quantity"]) for p in open_positions if p["instrument"] == instrument.symbol)
    if same + qty > limits.max_quantity_per_instrument:
        violations.append(f"Exposición en {instrument.symbol} {same + qty:g} > máximo "
                          f"{limits.max_quantity_per_instrument:g}")  # fmt: skip
    if realized_today <= -limits.max_daily_loss:
        violations.append(
            f"Pérdida diaria {realized_today:.2f} alcanza el máximo "
            f"−{limits.max_daily_loss:.2f}: no se abren más posiciones hoy"
        )
    rr = risk_reward(price, stop, target) if stop is not None and target is not None else None
    if limits.min_risk_reward and (rr is None or rr < limits.min_risk_reward):
        violations.append(f"Relación beneficio/riesgo {rr} < mínima {limits.min_risk_reward}")
    return {
        "allowed": not violations,
        "violations": violations,
        "risk": risk,
        "risk_pct_of_equity": risk / limits.account_equity * 100 if risk is not None else None,
        "aggregate_risk_after": open_risk + (risk or 0.0),
        "risk_reward": rr,
        "limits": limits.model_dump(),
    }


def drawdown_status(equity_curve: list[float], limits: RiskLimits) -> dict[str, Any]:
    peak = max(equity_curve) if equity_curve else limits.account_equity
    current = equity_curve[-1] if equity_curve else limits.account_equity
    return {"peak": peak, "current": current, "drawdown": peak - current,
            "drawdown_pct": (peak - current) / peak * 100 if peak else 0.0}  # fmt: skip
