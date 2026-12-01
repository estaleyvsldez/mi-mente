"""Technical Analysis Engine: indicadores con definiciones estándar y verificables.

Convenciones de las series:
- cada indicador devuelve una lista alineada con la entrada;
- ``None`` donde aún no hay datos suficientes: nunca un valor inventado.

| Indicador | Definición |
|---|---|
| SMA | Media aritmética de ``n`` valores |
| EMA | ``α = 2/(n+1)``; semilla = SMA de los ``n`` primeros |
| RSI | Wilder: medias de subidas y bajadas con suavizado ``1/n``; semilla = media simple |
| MACD | ``EMA12 − EMA26``; señal = EMA9 del MACD; histograma = MACD − señal |
| ATR | Wilder sobre el rango verdadero; el primer TR es ``high − low`` |
| Bollinger | SMA ± k·desviación típica **poblacional** de ``n`` valores |
| VWAP | Σ(precio típico·volumen)/Σvolumen, reiniciado en cada sesión |
| VWAP anclado | Igual, desde la barra de anclaje |
| Volume Profile | Volumen por nivel de precio; POC, Value Area (70 %), HVN y LVN |

Volume Profile con **barras**: el volumen de cada barra se reparte por igual entre los niveles
que tocó. Es una aproximación, y el resultado lo indica (``method``). Con **ticks** el reparto
es exacto (``method = "ticks"``).
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

from stanley.quant.data import Bar, Tick

Series = list[float | None]


def sma(values: Sequence[float], n: int) -> Series:
    _check(n)
    out: Series = [None] * len(values)
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= n:
            total -= values[i - n]
        if i >= n - 1:
            out[i] = total / n
    return out


def ema(values: Sequence[float | None], n: int) -> Series:
    """EMA sobre una serie que puede empezar con ``None`` (p. ej. el MACD)."""
    _check(n)
    out: Series = [None] * len(values)
    alpha = 2 / (n + 1)
    window: list[float] = []
    prev: float | None = None
    for i, value in enumerate(values):
        if value is None:
            continue
        if prev is None:
            window.append(value)
            if len(window) == n:
                prev = sum(window) / n
                out[i] = prev
            continue
        prev = alpha * value + (1 - alpha) * prev
        out[i] = prev
    return out


def rsi(values: Sequence[float], n: int = 14) -> Series:
    _check(n)
    out: Series = [None] * len(values)
    if len(values) <= n:
        return out
    gains = [max(values[i] - values[i - 1], 0.0) for i in range(1, len(values))]
    losses = [max(values[i - 1] - values[i], 0.0) for i in range(1, len(values))]
    avg_gain, avg_loss = sum(gains[:n]) / n, sum(losses[:n]) / n
    out[n] = _rsi_value(avg_gain, avg_loss)
    for i in range(n, len(gains)):
        avg_gain = (avg_gain * (n - 1) + gains[i]) / n
        avg_loss = (avg_loss * (n - 1) + losses[i]) / n
        out[i + 1] = _rsi_value(avg_gain, avg_loss)
    return out


def _rsi_value(gain: float, loss: float) -> float:
    if loss == 0:
        return 100.0 if gain > 0 else 50.0
    return 100 - 100 / (1 + gain / loss)


def macd(
    values: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> dict[str, Series]:
    if fast >= slow:
        raise ValueError("La EMA rápida debe ser menor que la lenta")
    f, s = ema(values, fast), ema(values, slow)
    line: Series = [
        a - b if a is not None and b is not None else None for a, b in zip(f, s, strict=True)
    ]
    sig = ema(line, signal)
    hist: Series = [
        a - b if a is not None and b is not None else None for a, b in zip(line, sig, strict=True)
    ]
    return {"macd": line, "signal": sig, "histogram": hist}


def true_range(bars: Sequence[Bar]) -> list[float]:
    out = []
    for i, b in enumerate(bars):
        if i == 0:
            out.append(b.high - b.low)
        else:
            prev = bars[i - 1].close
            out.append(max(b.high - b.low, abs(b.high - prev), abs(b.low - prev)))
    return out


def atr(bars: Sequence[Bar], n: int = 14) -> Series:
    _check(n)
    tr = true_range(bars)
    out: Series = [None] * len(bars)
    if len(tr) < n:
        return out
    value = sum(tr[:n]) / n
    out[n - 1] = value
    for i in range(n, len(tr)):
        value = (value * (n - 1) + tr[i]) / n
        out[i] = value
    return out


def bollinger(values: Sequence[float], n: int = 20, k: float = 2.0) -> dict[str, Series]:
    mid = sma(values, n)
    upper: Series = [None] * len(values)
    lower: Series = [None] * len(values)
    for i in range(n - 1, len(values)):
        m = mid[i]
        assert m is not None  # noqa: S101 - definido a partir de n-1
        sd = statistics.pstdev(values[i - n + 1 : i + 1])
        upper[i], lower[i] = m + k * sd, m - k * sd
    return {"middle": mid, "upper": upper, "lower": lower}


def typical(bar: Bar) -> float:
    return (bar.high + bar.low + bar.close) / 3


def vwap(bars: Sequence[Bar], session_key: Callable[[datetime], Any] | None = None) -> Series:
    """VWAP reiniciado cuando cambia ``session_key(ts)`` (por defecto: día UTC)."""
    key = session_key or (lambda ts: ts.date())
    out: Series = [None] * len(bars)
    pv = vol = 0.0
    current: Any = object()
    for i, b in enumerate(bars):
        k = key(b.ts)
        if k != current:
            current, pv, vol = k, 0.0, 0.0
        pv += typical(b) * b.volume
        vol += b.volume
        out[i] = pv / vol if vol else None
    return out


def anchored_vwap(bars: Sequence[Bar], anchor: int) -> Series:
    if not 0 <= anchor < len(bars):
        raise ValueError("Índice de anclaje fuera de los datos")
    out: Series = [None] * len(bars)
    pv = vol = 0.0
    for i in range(anchor, len(bars)):
        pv += typical(bars[i]) * bars[i].volume
        vol += bars[i].volume
        out[i] = pv / vol if vol else None
    return out


# --- Volume Profile -----------------------------------------------------------------------------
def _level(price: float, step: float) -> float:
    return round(round(price / step) * step, 10)


def profile_from_bars(bars: Sequence[Bar], step: float) -> dict[float, float]:
    profile: dict[float, float] = {}
    for b in bars:
        lo, hi = _level(b.low, step), _level(b.high, step)
        levels = max(1, round((hi - lo) / step) + 1)
        share = b.volume / levels
        for j in range(levels):
            level = _level(lo + j * step, step)
            profile[level] = profile.get(level, 0.0) + share
    return profile


def profile_from_ticks(ticks: Sequence[Tick], step: float) -> dict[float, float]:
    profile: dict[float, float] = {}
    for t in ticks:
        level = _level(t.price, step)
        profile[level] = profile.get(level, 0.0) + t.size
    return profile


def volume_profile(
    *,
    step: float,
    bars: Sequence[Bar] | None = None,
    ticks: Sequence[Tick] | None = None,
    value_area: float = 0.70,
    node_window: int = 2,
) -> dict[str, Any]:
    if (bars is None) == (ticks is None):
        raise ValueError("Indica barras o ticks (uno de los dos)")
    profile = (
        profile_from_ticks(ticks, step)
        if ticks is not None
        else profile_from_bars(bars or [], step)
    )
    if not profile:
        return {"levels": [], "poc": None, "vah": None, "val": None, "hvn": [], "lvn": []}
    levels = sorted(profile)
    volumes = [profile[p] for p in levels]
    total = sum(volumes)
    poc_i = max(range(len(levels)), key=lambda i: (volumes[i], -abs(i - len(levels) / 2)))
    lo, hi = _value_area(volumes, poc_i, value_area * total)
    hvn, lvn = _nodes(volumes, node_window)
    return {
        "method": "ticks" if ticks is not None else "bars (reparto uniforme por nivel)",
        "step": step,
        "total_volume": total,
        "levels": [
            {"price": p, "volume": round(v, 6)} for p, v in zip(levels, volumes, strict=True)
        ],
        "poc": levels[poc_i],
        "val": levels[lo],
        "vah": levels[hi],
        "value_area_pct": round(100 * sum(volumes[lo : hi + 1]) / total, 2),
        "hvn": [levels[i] for i in hvn],
        "lvn": [levels[i] for i in lvn],
    }


def _value_area(volumes: list[float], poc: int, target: float) -> tuple[int, int]:
    """Desde el POC se añade el nivel adyacente (arriba o abajo) con más volumen."""
    lo = hi = poc
    acc = volumes[poc]
    while acc < target and (lo > 0 or hi < len(volumes) - 1):
        up = volumes[hi + 1] if hi < len(volumes) - 1 else -1.0
        down = volumes[lo - 1] if lo > 0 else -1.0
        if up >= down:
            hi += 1
            acc += up
        else:
            lo -= 1
            acc += down
    return lo, hi


def _nodes(volumes: list[float], w: int) -> tuple[list[int], list[int]]:
    """HVN/LVN: máximos/mínimos locales estrictos en una ventana ±w (excluye los extremos)."""
    hvn, lvn = [], []
    for i in range(w, len(volumes) - w):
        window = volumes[i - w : i + w + 1]
        others = window[:w] + window[w + 1 :]
        if volumes[i] > max(others):
            hvn.append(i)
        elif volumes[i] < min(others):
            lvn.append(i)
    return hvn, lvn


def _check(n: int) -> None:
    if n < 1:
        raise ValueError("El periodo debe ser al menos 1")


def last(series: Series) -> float | None:
    return next((v for v in reversed(series) if v is not None), None)


def finite(series: Series) -> list[float]:
    return [v for v in series if v is not None and math.isfinite(v)]
