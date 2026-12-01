"""Utilidades de prueba: barras construidas a mano (valores conocidos, no son datos de mercado)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from stanley.quant.data import Bar

T0 = datetime(2024, 3, 4, 14, 30, tzinfo=UTC)  # lunes 09:30 Nueva York


def bar(
    i: int, o: float, h: float, low: float, c: float, v: float = 100.0, start: datetime = T0
) -> Bar:
    return Bar(start + timedelta(minutes=i), o, h, low, c, v)


def bars_from(rows: list[tuple[float, float, float, float]], start: datetime = T0) -> list[Bar]:
    return [bar(i, *row, start=start) for i, row in enumerate(rows)]


def closes_to_bars(closes: list[float], start: datetime = T0) -> list[Bar]:
    out, prev = [], closes[0]
    for i, c in enumerate(closes):
        out.append(bar(i, prev, max(prev, c), min(prev, c), c, start=start))
        prev = c
    return out
