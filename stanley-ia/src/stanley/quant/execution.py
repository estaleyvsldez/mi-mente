"""Broker and Execution Integration: adaptadores con las etapas separadas.

Etapas: **datos → análisis → generación de la orden → control de riesgo → envío → ejecución →
confirmación → gestión de la posición**.

- **Modo por defecto:** investigación y **simulación** (``SimulatedBroker``). Ejecuta órdenes
  a mercado al precio de referencia, con el deslizamiento configurado y sin enviar nada fuera.
- **Modo real (``live``):** **no hay ningún adaptador real implementado** (NinjaTrader e
  Interactive Brokers quedan pendientes). La API rechaza ese modo.
  - Cuando exista un adaptador real, deberá exigir una persona con sesión, permiso de
    administración, confirmación explícita por orden («CONFIRMO …») y el control de riesgo
    previo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from stanley.quant.instruments import InstrumentSpec


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instrument: str = Field(min_length=1, max_length=40)
    side: Literal["buy", "sell"]
    quantity: float = Field(gt=0)
    order_type: Literal["market"] = "market"  # el simulador solo ejecuta a mercado
    reference_price: float | None = Field(default=None, gt=0)  # si no, último cierre del dataset
    dataset_id: str | None = Field(default=None, max_length=36)
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    mode: Literal["simulation", "live"] = "simulation"
    reason: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _price_source(self) -> OrderIn:
        if self.reference_price is None and self.dataset_id is None:
            raise ValueError("Indica reference_price o dataset_id (último cierre)")
        return self


@dataclass(frozen=True)
class Fill:
    price: float
    quantity: float
    ts: datetime
    note: str


class BrokerAdapter(Protocol):
    name: str
    mode: str

    def execute(self, order: OrderIn, reference: float, instrument: InstrumentSpec) -> Fill: ...


class SimulatedBroker:
    """Ejecución simulada a mercado: precio de referencia ± deslizamiento en ticks."""

    name = "simulador"
    mode = "simulation"

    def __init__(self, slippage_ticks: float = 1.0) -> None:
        self.slippage_ticks = slippage_ticks

    def execute(self, order: OrderIn, reference: float, instrument: InstrumentSpec) -> Fill:
        direction = 1 if order.side == "buy" else -1
        price = instrument.round_to_tick(
            reference + direction * self.slippage_ticks * instrument.tick_size
        )
        return Fill(
            price,
            order.quantity,
            datetime.now(UTC),
            f"Simulado: referencia {reference:g} ± {self.slippage_ticks:g} ticks",
        )


LIVE_ADAPTERS: dict[str, BrokerAdapter] = {}  # ninguno implementado
LIVE_DISABLED = (
    "Ejecución real deshabilitada: no hay ningún adaptador de broker real implementado y "
    "probado (NinjaTrader e Interactive Brokers están pendientes)"
)


def apply_fill(
    position: dict[str, Any] | None, side: str, qty: float, price: float, point_value: float
) -> tuple[dict[str, Any], float]:
    """Nueva posición neta y P&L realizado al aplicar una ejecución (precio medio ponderado)."""
    signed = qty if side == "buy" else -qty
    if position is None or position["quantity"] == 0:
        return {"quantity": signed, "avg_price": price}, 0.0
    current, avg = position["quantity"], position["avg_price"]
    if current * signed > 0:  # aumenta en el mismo sentido
        total = current + signed
        return {"quantity": total, "avg_price": (avg * current + price * signed) / total}, 0.0
    closing = min(abs(signed), abs(current))
    realized = (price - avg) * closing * (1 if current > 0 else -1) * point_value
    remaining = current + signed
    if remaining == 0:
        return {"quantity": 0.0, "avg_price": avg}, realized
    if remaining * current > 0:  # reduce sin cambiar de sentido
        return {"quantity": remaining, "avg_price": avg}, realized
    return {"quantity": remaining, "avg_price": price}, realized  # se da la vuelta
