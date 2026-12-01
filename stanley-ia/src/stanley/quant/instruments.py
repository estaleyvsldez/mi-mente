"""Instrumentos: clase de activo, tamaño del tick, valor del punto, divisa y zona horaria.

Las especificaciones predefinidas son las **publicadas por cada mercado** (contratos CME y
convenciones de forex). Cualquier otro instrumento se define al importar sus datos.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

AssetClass = Literal["stock", "index", "future", "forex", "crypto", "option", "macro"]
ASSET_CLASSES: tuple[str, ...] = ("stock", "index", "future", "forex", "crypto", "option", "macro")


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str
    name: str
    asset_class: str
    tick_size: float
    point_value: float  # importe por 1,0 de movimiento de precio y por contrato/unidad
    currency: str = "USD"
    timezone: str = "UTC"  # zona del mercado (sesiones)
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.asset_class not in ASSET_CLASSES:
            raise ValueError(f"Clase de activo desconocida: {self.asset_class}")
        if not (self.tick_size > 0 and self.point_value > 0):
            raise ValueError("tick_size y point_value deben ser positivos")

    @property
    def tick_value(self) -> float:
        return self.tick_size * self.point_value

    def round_to_tick(self, price: float) -> float:
        ticks = round(price / self.tick_size)
        decimals = max(0, -math.floor(math.log10(self.tick_size)) + 2)
        return round(ticks * self.tick_size, decimals)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self) | {"tick_value": self.tick_value}


_CME = "America/Chicago"
PRESETS: dict[str, InstrumentSpec] = {
    s.symbol: s
    for s in (
        InstrumentSpec("ES", "E-mini S&P 500", "future", 0.25, 50.0, timezone=_CME),
        InstrumentSpec("MES", "Micro E-mini S&P 500", "future", 0.25, 5.0, timezone=_CME),
        InstrumentSpec("NQ", "E-mini Nasdaq-100", "future", 0.25, 20.0, timezone=_CME),
        InstrumentSpec("MNQ", "Micro E-mini Nasdaq-100", "future", 0.25, 2.0, timezone=_CME),
        InstrumentSpec("YM", "E-mini Dow ($5)", "future", 1.0, 5.0, timezone=_CME),
        InstrumentSpec("RTY", "E-mini Russell 2000", "future", 0.1, 50.0, timezone=_CME),
        InstrumentSpec("CL", "Crude Oil (WTI)", "future", 0.01, 1000.0, timezone=_CME),
        InstrumentSpec("GC", "Gold", "future", 0.1, 100.0, timezone=_CME),
        InstrumentSpec("6E", "Euro FX", "future", 0.00005, 125000.0, timezone=_CME),
        InstrumentSpec("EURUSD", "Euro / Dólar (lote estándar)", "forex", 0.00001, 100000.0),
        InstrumentSpec("GBPUSD", "Libra / Dólar (lote estándar)", "forex", 0.00001, 100000.0),
        InstrumentSpec("BTCUSD", "Bitcoin / Dólar", "crypto", 0.01, 1.0),
        InstrumentSpec("ETHUSD", "Ether / Dólar", "crypto", 0.01, 1.0),
    )
}


def preset(symbol: str) -> InstrumentSpec | None:
    return PRESETS.get(symbol.upper())


def generic(symbol: str, asset_class: str) -> InstrumentSpec:
    """Especificación neutra (acción, índice, cripto…): tick 0,01 y 1 unidad = 1 punto."""
    return InstrumentSpec(symbol.upper(), symbol.upper(), asset_class, 0.01, 1.0)
