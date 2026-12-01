"""Order Flow Engine: microestructura a partir de ticks, distinguiendo lo **observado** de lo
**inferido**.

## Lado agresor de cada operación

- ``observed`` (dato): la fuente da el lado agresor.
- ``quote_rule`` (inferencia, Lee-Ready): hay bid/ask. Precio ≥ ask → compra; ≤ bid → venta;
  en medio, según el lado del punto medio.
- ``tick_rule`` (inferencia): sin cotización. Subida → compra, bajada → venta, sin cambio → el
  lado anterior.

Cada resultado informa de cuántas operaciones hay de cada origen.

## Lo que exige datos que hoy no hay

- **Profundidad de mercado y DOM:** datos de nivel 2.
- **Icebergs:** una orden oculta solo se confirma viendo el libro (tamaño mostrado frente a
  ejecutado). Sin nivel 2 **no se afirma** ningún iceberg.
- **Absorción:** se señala como «posible», con su evidencia. Es una inferencia, no un hecho.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from stanley.quant.data import Tick

UNAVAILABLE = {
    "dom": "Requiere datos de nivel 2 (profundidad de mercado): proveedor no conectado",
    "market_depth": "Requiere datos de nivel 2: proveedor no conectado",
    "iceberg": "No se puede confirmar sin el libro de órdenes (tamaño mostrado vs ejecutado)",
}


def classify(ticks: Sequence[Tick]) -> tuple[list[int], Counter[str]]:
    """+1 compra agresora, −1 venta agresora, con el origen de cada clasificación."""
    sides: list[int] = []
    origins: Counter[str] = Counter()
    last_price: float | None = None
    last_side = 0
    for t in ticks:
        if t.side in ("buy", "sell"):
            side, origin = (1 if t.side == "buy" else -1), "observed"
        elif t.bid is not None and t.ask is not None and t.ask > t.bid:
            side, origin = _quote_rule(t, last_price, last_side), "quote_rule"
        else:
            side, origin = _tick_rule(t.price, last_price, last_side), "tick_rule"
        if side == 0:
            origin = "unclassified"
        sides.append(side)
        origins[origin] += 1
        last_price, last_side = t.price, side or last_side
    return sides, origins


def _quote_rule(t: Tick, last_price: float | None, last_side: int) -> int:
    assert t.bid is not None  # noqa: S101 - comprobado por quien llama
    assert t.ask is not None  # noqa: S101
    if t.price >= t.ask:
        return 1
    if t.price <= t.bid:
        return -1
    mid = (t.bid + t.ask) / 2
    if t.price != mid:
        return 1 if t.price > mid else -1
    return _tick_rule(t.price, last_price, last_side)


def _tick_rule(price: float, last_price: float | None, last_side: int) -> int:
    if last_price is None:
        return 0
    if price > last_price:
        return 1
    if price < last_price:
        return -1
    return last_side


def _basis(origins: Counter[str]) -> dict[str, Any]:
    total = sum(origins.values()) or 1
    observed = origins.get("observed", 0)
    return {
        "observed_pct": round(100 * observed / total, 2),
        "inferred_pct": round(100 * (total - observed - origins.get("unclassified", 0)) / total, 2),
        "counts": dict(origins),
        "label": "observado" if observed == total else "inferido" if observed == 0 else "mixto",
    }


def _bucket(ts: datetime, seconds: int) -> datetime:
    return datetime.fromtimestamp(int(ts.timestamp()) // seconds * seconds, UTC)


def _level(price: float, step: float) -> float:
    return round(round(price / step) * step, 10)


def delta_bars(ticks: Sequence[Tick], seconds: int) -> dict[str, Any]:
    """Volumen comprador/vendedor, delta y delta acumulado por barra temporal."""
    sides, origins = classify(ticks)
    rows: dict[datetime, dict[str, float]] = {}
    for t, side in zip(ticks, sides, strict=True):
        key = _bucket(t.ts, seconds)
        row = rows.setdefault(
            key,
            {
                "buy": 0.0,
                "sell": 0.0,
                "unclassified": 0.0,
                "open": t.price,
                "high": t.price,
                "low": t.price,
                "close": t.price,
            },
        )
        row["buy" if side > 0 else "sell" if side < 0 else "unclassified"] += t.size
        row["high"], row["low"], row["close"] = (
            max(row["high"], t.price),
            min(row["low"], t.price),
            t.price,
        )
    cumulative = 0.0
    out = []
    for key in sorted(rows):
        r = rows[key]
        delta = r["buy"] - r["sell"]
        cumulative += delta
        out.append(
            {
                "ts": key.isoformat(),
                **{k: round(v, 10) for k, v in r.items()},
                "delta": delta,
                "cumulative_delta": cumulative,
            }
        )
    return {"bars": out, "basis": _basis(origins), "bar_seconds": seconds}


def footprint(
    ticks: Sequence[Tick],
    seconds: int,
    step: float,
    *,
    ratio: float = 3.0,
    min_volume: float = 10,
    stacked: int = 3,
) -> dict[str, Any]:
    """Footprint (venta × compra por nivel) con desequilibrios diagonales y apilados."""
    sides, origins = classify(ticks)
    cells: dict[datetime, dict[float, list[float]]] = defaultdict(
        lambda: defaultdict(lambda: [0.0, 0.0])
    )
    for t, side in zip(ticks, sides, strict=True):
        if side == 0:
            continue
        cells[_bucket(t.ts, seconds)][_level(t.price, step)][0 if side < 0 else 1] += t.size
    bars = []
    for key in sorted(cells):
        levels = cells[key]
        prices = sorted(levels, reverse=True)
        imbalances = _imbalances(levels, prices, step, ratio, min_volume)
        bars.append(
            {
                "ts": key.isoformat(),
                "levels": [
                    {
                        "price": p,
                        "bid": levels[p][0],
                        "ask": levels[p][1],
                        "delta": levels[p][1] - levels[p][0],
                    }
                    for p in prices
                ],
                "imbalances": imbalances,
                "stacked": _stacked(imbalances, step, stacked),
                "poc": max(prices, key=lambda p: sum(levels[p])),
            }
        )
    return {
        "bars": bars,
        "basis": _basis(origins),
        "step": step,
        "criterion": f"desequilibrio diagonal ≥ {ratio}× y volumen ≥ {min_volume}; "
        f"apilado = {stacked}+ niveles seguidos",
    }


def _imbalances(
    levels: dict[float, list[float]],
    prices: list[float],
    step: float,
    ratio: float,
    min_volume: float,
) -> list[dict[str, Any]]:
    out = []
    for p in prices:
        ask = levels[p][1]
        bid_below = levels.get(_level(p - step, step), [0.0, 0.0])[0]
        if ask >= min_volume and ask >= ratio * max(bid_below, 1e-12):
            out.append({"price": p, "side": "buy", "volume": ask, "versus": bid_below})
        bid = levels[p][0]
        ask_above = levels.get(_level(p + step, step), [0.0, 0.0])[1]
        if bid >= min_volume and bid >= ratio * max(ask_above, 1e-12):
            out.append({"price": p, "side": "sell", "volume": bid, "versus": ask_above})
    return out


def _stacked(imbalances: list[dict[str, Any]], step: float, n: int) -> list[dict[str, Any]]:
    out = []
    for side in ("buy", "sell"):
        prices = sorted(i["price"] for i in imbalances if i["side"] == side)
        run = [prices[0]] if prices else []
        for a, b in pairwise(prices):
            if abs(b - a - step) < step / 1000:
                run.append(b)
            else:
                if len(run) >= n:
                    out.append({"side": side, "from": run[0], "to": run[-1], "levels": len(run)})
                run = [b]
        if len(run) >= n:
            out.append({"side": side, "from": run[0], "to": run[-1], "levels": len(run)})
    return out


def large_trades(
    ticks: Sequence[Tick], *, min_size: float | None = None, percentile: float = 99
) -> dict[str, Any]:
    if not ticks:
        return {"trades": [], "threshold": None}
    sizes = sorted(t.size for t in ticks)
    index = min(len(sizes) - 1, int(len(sizes) * percentile / 100))
    threshold = min_size if min_size is not None else sizes[index]
    sides, _ = classify(ticks)
    found = [
        {
            "ts": t.ts.isoformat(),
            "price": t.price,
            "size": t.size,
            "side": "buy" if s > 0 else "sell" if s < 0 else None,
            "side_origin": "observed" if t.side else "inferred",
        }
        for t, s in zip(ticks, sides, strict=True)
        if t.size >= threshold
    ]
    criterion = f"tamaño ≥ {threshold:g}" + ("" if min_size else f" (percentil {percentile:g})")
    return {
        "trades": found[-200:],
        "count": len(found),
        "threshold": threshold,
        "criterion": criterion,
    }


def absorption(
    ticks: Sequence[Tick], seconds: int, step: float, *, volume_multiple: float = 2.0
) -> dict[str, Any]:
    """Posible absorción (INFERENCIA).

    Criterio: una barra con volumen ≥ ``volume_multiple`` veces la mediana y un delta fuerte en
    un sentido, cuyo precio de cierre no avanza en ese sentido. Por ejemplo, venta agresiva
    intensa pero cierre por encima de la apertura.
    """
    data = delta_bars(ticks, seconds)
    bars = data["bars"]
    if len(bars) < 5:
        return {"candidates": [], "basis": data["basis"], "kind": "inference"}
    median_vol = statistics.median(b["buy"] + b["sell"] for b in bars) or 1.0
    found = []
    for b in bars:
        volume = b["buy"] + b["sell"]
        if volume < volume_multiple * median_vol or volume == 0:
            continue
        share = b["delta"] / volume
        moved = b["close"] - b["open"]
        if share <= -0.3 and moved >= 0:
            found.append(_absorb(b, "compradora (absorbe ventas)", share, moved, median_vol))
        elif share >= 0.3 and moved <= 0:
            found.append(_absorb(b, "vendedora (absorbe compras)", share, moved, median_vol))
    return {
        "candidates": found,
        "kind": "inference",
        "basis": data["basis"],
        "criterion": f"volumen ≥ {volume_multiple}× la mediana, |delta|/volumen ≥ 0,3 y el precio "
        "no avanza en el sentido del delta",
        "warning": "Posible absorción: es una inferencia, no confirma órdenes ocultas (iceberg)",
    }


def _absorb(
    b: dict[str, Any], side: str, share: float, moved: float, median: float
) -> dict[str, Any]:
    return {
        "ts": b["ts"],
        "side": side,
        "volume": b["buy"] + b["sell"],
        "volume_vs_median": round((b["buy"] + b["sell"]) / median, 2),
        "delta_share": round(share, 3),
        "price_change": moved,
    }


def volume_clusters(ticks: Sequence[Tick], step: float, top: int = 5) -> list[dict[str, Any]]:
    profile: dict[float, float] = defaultdict(float)
    for t in ticks:
        profile[_level(t.price, step)] += t.size
    total = sum(profile.values()) or 1.0
    return [
        {"price": p, "volume": v, "share_pct": round(100 * v / total, 2)}
        for p, v in sorted(profile.items(), key=lambda kv: -kv[1])[:top]
    ]


def spread_stats(ticks: Sequence[Tick]) -> dict[str, Any]:
    spreads = [t.ask - t.bid for t in ticks if t.bid is not None and t.ask is not None]
    if not spreads:
        return {"available": False, "reason": "Los ticks no traen bid/ask"}
    return {
        "available": True,
        "mean": statistics.fmean(spreads),
        "median": statistics.median(spreads),
        "max": max(spreads),
        "samples": len(spreads),
    }
