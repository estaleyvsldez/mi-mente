"""Datos **sintéticos** reproducibles, SOLO para pruebas y demostraciones.

No representan ningún mercado. Todo conjunto creado así queda marcado ``synthetic=True`` y su
origen es ``synthetic``. Cada resultado que los usa lleva la advertencia ``SYNTHETIC_WARNING``.
Se generan con una semilla fija: la misma semilla produce siempre los mismos datos.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta

from stanley.quant.data import Bar, Tick

SYNTHETIC_WARNING = "DATOS SINTÉTICOS — generados para pruebas; no representan ningún mercado"


def bars(
    *,
    seed: int,
    start: datetime,
    count: int,
    seconds: int = 60,
    price: float = 100.0,
    tick: float = 0.25,
    drift: float = 0.0,
    vol: float = 0.001,
    regime_every: int = 0,
) -> list[Bar]:
    """Paseo aleatorio log-normal con volumen; opcionalmente alterna regímenes de tendencia."""
    rng = random.Random(seed)  # noqa: S311 - datos reproducibles con semilla, no criptografía
    out: list[Bar] = []
    close = price
    trend = drift
    for i in range(count):
        if regime_every and i % regime_every == 0:
            trend = rng.choice((-1, 1)) * abs(drift or vol / 4)
        open_ = close
        path = [open_]
        for _ in range(4):
            path.append(path[-1] * math.exp(trend / 4 + rng.gauss(0, vol / 2)))
        close = _round(path[-1], tick)
        high = _round(max(path) * (1 + abs(rng.gauss(0, vol / 4))), tick)
        low = _round(min(path) * (1 - abs(rng.gauss(0, vol / 4))), tick)
        open_ = _round(open_, tick)
        high, low = max(high, open_, close), min(low, open_, close)
        volume = float(int(rng.lognormvariate(6, 0.5)))
        buy = float(
            int(volume * min(max(rng.gauss(0.5 + 40 * (close - open_) / open_, 0.1), 0.05), 0.95))
        )
        out.append(
            Bar(
                start + timedelta(seconds=i * seconds),
                open_,
                high,
                low,
                close,
                volume,
                volume - buy,
                buy,
            )
        )
    return out


def ticks(
    *, seed: int, start: datetime, count: int, price: float = 100.0, tick: float = 0.25
) -> list[Tick]:
    """Operaciones con bid/ask y lado agresor observado (sintético)."""
    rng = random.Random(seed)  # noqa: S311 - datos reproducibles con semilla, no criptografía
    out: list[Tick] = []
    mid = price
    ts = start
    for _ in range(count):
        mid = _round(mid + rng.choice((-1, 0, 0, 1)) * tick, tick)
        bid, ask = mid, mid + tick
        side = rng.choice(("buy", "sell"))
        size = float(rng.choice((1, 1, 1, 2, 3, 5, 10, 25)))
        ts += timedelta(milliseconds=rng.randint(10, 900))
        out.append(Tick(ts, ask if side == "buy" else bid, size, bid, ask, side))
    return out


def _round(value: float, tick: float) -> float:
    return round(round(value / tick) * tick, 10)
