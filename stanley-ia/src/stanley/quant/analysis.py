"""Market Analysis Engine: tendencia, estructura, volatilidad, momentum, rangos, liquidez,
correlaciones, sesiones y multitemporalidad.

Cada resultado incluye el periodo analizado y el número de barras. Las etiquetas («alcista»,
«lateral»…) siempre van con la cifra que las justifica y su criterio, nunca solas.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import timedelta
from itertools import pairwise
from typing import Any
from zoneinfo import ZoneInfo

from stanley.quant import indicators as ind
from stanley.quant import stats
from stanley.quant.data import Bar, timeframe_seconds
from stanley.quant.sessions import SESSIONS, align_completed, resample


def period(bars: Sequence[Bar]) -> dict[str, Any]:
    return {
        "from": bars[0].ts.isoformat() if bars else None,
        "to": bars[-1].ts.isoformat() if bars else None,
        "bars": len(bars),
    }


def log_returns(bars: Sequence[Bar]) -> list[float]:
    return [math.log(b.close / a.close) for a, b in pairwise(bars)]


def periods_per_year(bars: Sequence[Bar], asset_class: str = "stock") -> tuple[float, str]:
    """Periodos por año: días de negociación por año × barras por día observadas."""
    days_per_year = 365.0 if asset_class == "crypto" else 252.0
    if len(bars) < 2:
        return days_per_year, "sin datos suficientes"
    per_day = Counter(b.ts.date() for b in bars)
    bars_per_day = statistics.median(per_day.values()) if len(per_day) > 1 else 1.0
    seconds = (bars[1].ts - bars[0].ts).total_seconds()
    if seconds >= 86400:
        bars_per_day = 1.0
    return days_per_year * bars_per_day, (
        f"{int(days_per_year)} días × {bars_per_day:g} barras/día (mediana observada)"
    )


# --- tendencia y estructura -------------------------------------------------------------------
def trend(bars: Sequence[Bar], window: int = 50) -> dict[str, Any]:
    """Tendencia = deriva media de los rendimientos distinta de cero (prueba t, p < 0,05).

    No se usa la regresión del precio contra el tiempo: sobre un paseo aleatorio esa regresión
    da pendientes "significativas" espurias (los precios no son independientes entre sí; los
    rendimientos, aproximadamente, sí).
    """
    data = list(bars[-window - 1 :])
    rets = log_returns(data)
    closes = [b.close for b in bars]
    fast, slow = ind.last(ind.ema(closes, 20)), ind.last(ind.ema(closes, 50))
    test = stats.t_test_one(rets)
    if test["p"] is None or len(rets) < 10:
        return {"label": "sin datos suficientes", "period": period(data)}
    label = "lateral"
    if test["p"] < 0.05:
        label = "alcista" if stats.mean(rets) > 0 else "bajista"
    return {
        "label": label,
        "criterion": (
            f"media de los {len(rets)} últimos rendimientos logarítmicos distinta de 0 "
            "(prueba t, p < 0,05); «lateral» = sin deriva demostrable"
        ),
        "mean_return_pct_per_bar": stats.mean(rets) * 100,
        "t": test["t"],
        "p": test["p"],
        "n": len(rets),
        "ema20_above_ema50": (fast > slow) if fast is not None and slow is not None else None,
        "period": period(data),
    }


def swings(bars: Sequence[Bar], strength: int = 3) -> list[dict[str, Any]]:
    """Pivotes: máximo/mínimo estricto frente a ``strength`` barras a cada lado.

    Un pivote solo se **confirma** ``strength`` barras después (``confirmed_at``), y el análisis
    de estructura usa ese instante, nunca el del pivote: sin look-ahead.
    """
    out: list[dict[str, Any]] = []
    k = strength
    bars = list(bars)
    for i in range(k, len(bars) - k):
        window = bars[i - k : i + k + 1]
        others = window[:k] + window[k + 1 :]
        kind = None
        if bars[i].high > max(b.high for b in others):
            kind, price = "high", bars[i].high
        elif bars[i].low < min(b.low for b in others):
            kind, price = "low", bars[i].low
        if kind:
            out.append(
                {
                    "kind": kind,
                    "index": i,
                    "price": price,
                    "ts": bars[i].ts.isoformat(),
                    "confirmed_index": i + k,
                    "confirmed_at": bars[i + k].ts.isoformat(),
                }
            )
    return out


def structure(bars: Sequence[Bar], strength: int = 3) -> dict[str, Any]:
    """HH/HL/LH/LL y rupturas: BOS (a favor de la estructura) y CHoCH (cambio de carácter).

    Una ruptura es un **cierre** más allá del último pivote ya confirmado.
    """
    points = swings(bars, strength)
    labels = _label_swings(points)
    by_confirm: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for p in points:
        by_confirm[p["confirmed_index"]].append(p)
    last_high = last_low = None
    bias = "indefinida"
    events = []
    for i, bar in enumerate(bars):
        for p in by_confirm.get(i, []):
            if p["kind"] == "high":
                last_high = p
            else:
                last_low = p
        if last_high and bar.close > last_high["price"]:
            kind = "BOS" if bias == "alcista" else "CHoCH"
            events.append(_event(kind, "alcista", bar, last_high))
            bias, last_high = "alcista", None
        elif last_low and bar.close < last_low["price"]:
            kind = "BOS" if bias == "bajista" else "CHoCH"
            events.append(_event(kind, "bajista", bar, last_low))
            bias, last_low = "bajista", None
    return {
        "bias": bias,
        "swings": labels[-20:],
        "events": events[-20:],
        "period": period(bars),
        "criterion": f"pivotes de fuerza {strength}; ruptura = cierre más allá del pivote",
    }


def _event(kind: str, direction: str, bar: Bar, pivot: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": kind,
        "direction": direction,
        "ts": bar.ts.isoformat(),
        "close": bar.close,
        "level": pivot["price"],
        "pivot_ts": pivot["ts"],
    }


def _label_swings(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prev: dict[str, float] = {}
    out = []
    for p in points:
        before = prev.get(p["kind"])
        if before is None:
            tag = "H" if p["kind"] == "high" else "L"
        elif p["kind"] == "high":
            tag = "HH" if p["price"] > before else "LH"
        else:
            tag = "HL" if p["price"] > before else "LL"
        prev[p["kind"]] = p["price"]
        out.append(p | {"label": tag})
    return out


# --- volatilidad, momentum, rangos, liquidez --------------------------------------------------
def volatility(bars: Sequence[Bar], asset_class: str = "stock", n: int = 14) -> dict[str, Any]:
    rets = log_returns(bars)
    ppy, basis = periods_per_year(bars, asset_class)
    atr_value = ind.last(ind.atr(bars, n))
    parkinson = (
        math.sqrt(sum(math.log(b.high / b.low) ** 2 for b in bars) / (4 * math.log(2) * len(bars)))
        if bars
        else None
    )
    return {
        "atr": atr_value,
        "atr_pct": atr_value / bars[-1].close * 100 if atr_value else None,
        "realized_vol_annual_pct": stats.stdev(rets) * math.sqrt(ppy) * 100
        if len(rets) > 1
        else None,
        "parkinson_vol_annual_pct": parkinson * math.sqrt(ppy) * 100 if parkinson else None,
        "annualization": basis,
        "period": period(bars),
    }


def momentum(bars: Sequence[Bar], n: int = 10) -> dict[str, Any]:
    closes = [b.close for b in bars]
    roc = (closes[-1] / closes[-1 - n] - 1) * 100 if len(closes) > n else None
    return {
        "roc_pct": roc,
        "roc_bars": n,
        "rsi14": ind.last(ind.rsi(closes, 14)),
        "macd_hist": ind.last(ind.macd(closes)["histogram"]),
        "period": period(bars),
    }


def range_stats(bars: Sequence[Bar], n: int = 20) -> dict[str, Any]:
    window = list(bars[-n:])
    if not window:
        return {}
    hi, lo = max(b.high for b in window), min(b.low for b in window)
    inside = sum(1 for a, b in pairwise(window) if b.high <= a.high and b.low >= a.low)
    return {
        "high": hi,
        "low": lo,
        "width": hi - lo,
        "position_pct": (window[-1].close - lo) / (hi - lo) * 100 if hi > lo else None,
        "avg_bar_range": statistics.fmean(b.high - b.low for b in window),
        "inside_bars": inside,
        "period": period(window),
    }


def liquidity(bars: Sequence[Bar], tz: str = "UTC") -> dict[str, Any]:
    """Volumen y volumen relativo frente a la media de la misma hora del día (intradía)."""
    if not bars:
        return {}
    zone = ZoneInfo(tz)
    by_slot: dict[tuple[int, int], list[float]] = defaultdict(list)
    for b in bars[:-1]:
        local = b.ts.astimezone(zone)
        by_slot[(local.hour, local.minute)].append(b.volume)
    last = bars[-1]
    slot = by_slot.get((last.ts.astimezone(zone).hour, last.ts.astimezone(zone).minute), [])
    base = statistics.fmean(slot) if slot else statistics.fmean(b.volume for b in bars)
    return {
        "avg_volume": statistics.fmean(b.volume for b in bars),
        "last_volume": last.volume,
        "relative_volume": last.volume / base if base else None,
        "relative_basis": "misma hora del día" if slot else "media de todas las barras",
        "zero_volume_pct": 100 * sum(1 for b in bars if b.volume == 0) / len(bars),
        "period": period(bars),
    }


# --- correlaciones ----------------------------------------------------------------------------
def correlations(series: dict[str, Sequence[Bar]]) -> dict[str, Any]:
    """Correlación de rendimientos en los instantes comunes (Pearson y Spearman)."""
    names = list(series)
    if len(names) < 2:
        raise ValueError("Hacen falta al menos dos series")
    closes = {n: {b.ts: b.close for b in s} for n, s in series.items()}
    common = sorted(set.intersection(*(set(c) for c in closes.values())))
    rets = {n: [math.log(closes[n][b] / closes[n][a]) for a, b in pairwise(common)] for n in names}
    matrix = []
    for a in names:
        row = []
        for b in names:
            row.append(
                {
                    "pearson": stats.pearson(rets[a], rets[b]),
                    "spearman": stats.spearman(rets[a], rets[b]),
                }
            )
        matrix.append(row)
    return {
        "names": names,
        "matrix": matrix,
        "observations": max(len(common) - 1, 0),
        "from": common[0].isoformat() if common else None,
        "to": common[-1].isoformat() if common else None,
        "note": "Correlación de rendimientos en instantes comunes; no implica causalidad",
    }


# --- sesiones y multitemporalidad -------------------------------------------------------------
def session_stats(bars: Sequence[Bar], names: list[str] | None = None) -> dict[str, Any]:
    chosen = names or ["asia_tokyo", "london", "new_york_rth"]
    total_volume = sum(b.volume for b in bars) or 1.0
    out = {}
    for name in chosen:
        session = SESSIONS[name]
        members = [(a, b) for a, b in pairwise(bars) if session.contains(b.ts)]
        rets = [math.log(b.close / a.close) for a, b in members]
        out[name] = {
            "definition": session.as_dict(),
            "bars": len(members),
            "volume_share_pct": 100 * sum(b.volume for _, b in members) / total_volume,
            "avg_bar_range": (
                statistics.fmean(b.high - b.low for _, b in members) if members else None
            ),
            "mean_return_bps": stats.mean(rets) * 1e4 if rets else None,
            "volatility_bps": stats.stdev(rets) * 1e4 if len(rets) > 1 else None,
        }
    return {
        "sessions": out,
        "period": period(bars),
        "note": "Horarios convencionales configurables; no incluyen festivos",
    }


def multi_timeframe(
    bars: list[Bar], base_timeframe: str, frames: list[str], tz: str = "UTC"
) -> dict[str, Any]:
    """Tendencia en varias temporalidades y su alineación, usando solo barras **cerradas**."""
    base = timeframe_seconds(base_timeframe)
    out: dict[str, Any] = {}
    directions = []
    for frame in frames:
        seconds = timeframe_seconds(frame)
        if seconds < base:
            raise ValueError(f"{frame} es menor que la temporalidad base {base_timeframe}")
        higher = resample(bars, seconds, tz=tz)
        complete = [
            b
            for b, c, e in zip(higher.bars, higher.counts, higher.ends, strict=True)
            if e <= bars[-1].ts + timedelta(seconds=base)
        ]
        info = (
            trend(complete, window=min(50, len(complete)))
            if len(complete) >= 3
            else {"label": "sin datos suficientes"}
        )
        ema_fast = ind.ema([b.close for b in higher.bars], 20)
        aligned = align_completed(bars, base, higher, ema_fast)
        out[frame] = {
            "trend": info,
            "closed_bars": len(complete),
            "ema20_visible_at_last_base_bar": aligned[-1] if aligned else None,
        }
        directions.append(info.get("label"))
    agreement = (
        directions[0] if directions and all(d == directions[0] for d in directions) else "mixta"
    )
    return {
        "frames": out,
        "agreement": agreement,
        "period": period(bars),
        "note": "Cada temporalidad superior solo usa barras ya cerradas",
    }


def overview(bars: list[Bar], asset_class: str = "stock", tz: str = "UTC") -> dict[str, Any]:
    return {
        "period": period(bars),
        "last": {"ts": bars[-1].ts.isoformat(), "close": bars[-1].close} if bars else None,
        "trend": trend(bars),
        "structure": structure(bars),
        "volatility": volatility(bars, asset_class),
        "momentum": momentum(bars),
        "range": range_stats(bars),
        "liquidity": liquidity(bars, tz),
    }
