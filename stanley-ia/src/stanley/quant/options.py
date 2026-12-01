"""Options Flow Engine: valoración, griegas, volatilidad implícita y flujo de opciones.

- **Modelo:** Black-Scholes-Merton europeo con dividendo continuo ``q``.
  - La vega y el rho se expresan por 1 punto porcentual; la theta, por día natural (/365).
  - Para opciones americanas sobre acciones con dividendos es una aproximación, y se indica.
- **IV:** se resuelve por bisección y se devuelve ``None`` si el precio está fuera de los
  límites del modelo (p. ej. por debajo del valor intrínseco).
- **IV de la fuente frente a calculada:** se distinguen siempre (``iv_source`` y
  ``iv_computed``).
- **Interpretación:** **no** se deduce si es alcista o bajista a partir de una compra o venta
  aislada, porque puede ser una cobertura, un cierre o una pata de una estructura.
  - Apertura o cierre solo se informa si la fuente lo trae.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime
from statistics import NormalDist
from typing import Any

N = NormalDist()
NO_DIRECTION = (
    "No se infiere dirección: una operación aislada puede ser cobertura, cierre o una pata de "
    "una estrategia de varias opciones"
)


def _d1d2(s: float, k: float, t: float, r: float, q: float, sigma: float) -> tuple[float, float]:
    d1 = (math.log(s / k) + (r - q + sigma * sigma / 2) * t) / (sigma * math.sqrt(t))
    return d1, d1 - sigma * math.sqrt(t)


def price(
    right: str, s: float, k: float, t: float, r: float, sigma: float, q: float = 0.0
) -> float:
    _validate(right, s, k, t, sigma)
    d1, d2 = _d1d2(s, k, t, r, q, sigma)
    disc_q, disc_r = math.exp(-q * t), math.exp(-r * t)
    if right == "C":
        return s * disc_q * N.cdf(d1) - k * disc_r * N.cdf(d2)
    return k * disc_r * N.cdf(-d2) - s * disc_q * N.cdf(-d1)


def greeks(
    right: str, s: float, k: float, t: float, r: float, sigma: float, q: float = 0.0
) -> dict[str, float]:
    _validate(right, s, k, t, sigma)
    d1, d2 = _d1d2(s, k, t, r, q, sigma)
    disc_q, disc_r = math.exp(-q * t), math.exp(-r * t)
    pdf = N.pdf(d1)
    gamma = disc_q * pdf / (s * sigma * math.sqrt(t))
    vega = s * disc_q * pdf * math.sqrt(t) / 100
    common = -s * disc_q * pdf * sigma / (2 * math.sqrt(t))
    if right == "C":
        delta = disc_q * N.cdf(d1)
        theta = common - r * k * disc_r * N.cdf(d2) + q * s * disc_q * N.cdf(d1)
        rho = k * t * disc_r * N.cdf(d2) / 100
    else:
        delta = -disc_q * N.cdf(-d1)
        theta = common + r * k * disc_r * N.cdf(-d2) - q * s * disc_q * N.cdf(-d1)
        rho = -k * t * disc_r * N.cdf(-d2) / 100
    return {"delta": delta, "gamma": gamma, "vega": vega, "theta": theta / 365, "rho": rho}


def implied_vol(
    right: str, market: float, s: float, k: float, t: float, r: float, q: float = 0.0
) -> float | None:
    """Volatilidad implícita por bisección en [0,0001; 5]; ``None`` si no hay solución."""
    lo, hi = 1e-4, 5.0
    try:
        p_lo, p_hi = price(right, s, k, t, r, lo, q), price(right, s, k, t, r, hi, q)
    except ValueError:
        return None
    if not p_lo <= market <= p_hi:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if price(right, s, k, t, r, mid, q) < market:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-9:
            break
    return (lo + hi) / 2


def _validate(right: str, s: float, k: float, t: float, sigma: float) -> None:
    if right not in ("C", "P"):
        raise ValueError("right debe ser 'C' o 'P'")
    if s <= 0 or k <= 0 or t <= 0 or sigma <= 0:
        raise ValueError("S, K, T y sigma deben ser positivos")


def years_to(expiration: str, asof: datetime) -> float:
    days = (date.fromisoformat(expiration) - asof.date()).days
    return max(days, 0) / 365


def iv_rank(history: Sequence[float], current: float) -> dict[str, Any]:
    """IV Rank (posición en el rango) e IV Percentile (% de días con IV inferior)."""
    if len(history) < 20:
        return {
            "rank": None,
            "percentile": None,
            "reason": f"Hacen falta ≥ 20 observaciones de IV; hay {len(history)}",
        }
    lo, hi = min(history), max(history)
    return {
        "rank": (current - lo) / (hi - lo) * 100 if hi > lo else None,
        "percentile": 100 * sum(1 for v in history if v < current) / len(history),
        "observations": len(history),
        "min": lo,
        "max": hi,
    }


def chain_analysis(
    quotes: Sequence[dict[str, Any]],
    *,
    rate: float = 0.0,
    dividend: float = 0.0,
    multiplier: float = 100.0,
    unusual_ratio: float = 2.0,
    unusual_min_volume: float = 500,
    large_notional: float = 250_000,
) -> dict[str, Any]:
    """Resumen de una cadena de opciones (cotizaciones con volumen/OI y, si hay, operaciones)."""
    if not quotes:
        return {"contracts": 0}
    calls = [q for q in quotes if q["right"] == "C"]
    puts = [q for q in quotes if q["right"] == "P"]

    def total(rows: list[dict[str, Any]], key: str) -> float:
        return sum(q.get(key) or 0.0 for q in rows)

    enriched = [_enrich(q, rate, dividend) for q in quotes]
    unusual = [
        _flag(q, f"volumen ≥ {unusual_ratio:g}× OI")
        for q in enriched
        if (q.get("volume") or 0) >= unusual_min_volume
        and (q.get("volume") or 0) >= unusual_ratio * max(q.get("open_interest") or 0, 1)
    ]
    large = [
        _flag(q, f"prima ≥ {large_notional:g}") | {"notional": _notional(q, multiplier)}
        for q in enriched
        if _notional(q, multiplier) >= large_notional
    ]
    call_vol, put_vol = total(calls, "volume"), total(puts, "volume")
    call_oi, put_oi = total(calls, "open_interest"), total(puts, "open_interest")
    return {
        "contracts": len(quotes),
        "call_volume": call_vol,
        "put_volume": put_vol,
        "call_open_interest": call_oi,
        "put_open_interest": put_oi,
        "put_call_volume_ratio": put_vol / call_vol if call_vol else None,
        "put_call_oi_ratio": put_oi / call_oi if call_oi else None,
        "expirations": _by_expiration(enriched),
        "unusual_activity": unusual[:100],
        "large_trades": large[:100],
        "open_close_known": sum(1 for q in quotes if q.get("open_close")),
        "interpretation": NO_DIRECTION,
        "model": "Black-Scholes-Merton europeo (aproximación para opciones americanas)",
    }


def _notional(q: dict[str, Any], multiplier: float) -> float:
    if not q.get("trade_size") or not q.get("_px"):
        return 0.0
    return float(q["trade_size"]) * float(q["_px"]) * multiplier


def _mid(q: dict[str, Any]) -> float | None:
    bid, ask = q.get("bid"), q.get("ask")
    if bid and ask and ask >= bid:
        return (float(bid) + float(ask)) / 2
    last = q.get("last")
    return float(last) if last else None


def _enrich(q: dict[str, Any], rate: float, dividend: float) -> dict[str, Any]:
    out = dict(q)
    px = _mid(q)
    out["_px"] = px
    s, asof = q.get("underlying_price"), q.get("ts")
    out["iv_source"] = q.get("iv")
    out["iv_computed"] = None
    if px and s and isinstance(asof, datetime):
        t = years_to(q["expiration"], asof)
        if t > 0:
            iv = implied_vol(q["right"], px, s, q["strike"], t, rate, dividend)
            out["iv_computed"] = iv
            if iv:
                out["greeks"] = greeks(q["right"], s, q["strike"], t, rate, iv, dividend)
    volume, oi = q.get("volume"), q.get("open_interest")
    out["volume_oi"] = volume / oi if volume and oi else None
    return out


def _flag(q: dict[str, Any], reason: str) -> dict[str, Any]:
    keys = (
        "expiration",
        "strike",
        "right",
        "volume",
        "open_interest",
        "volume_oi",
        "iv_source",
        "iv_computed",
        "trade_size",
        "open_close",
    )
    return {k: q.get(k) for k in keys} | {"reason": reason, "direction": NO_DIRECTION}


def _by_expiration(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for q in rows:
        groups[q["expiration"]].append(q)
    out = []
    for expiration in sorted(groups):
        group = groups[expiration]
        spot = next((q.get("underlying_price") for q in group if q.get("underlying_price")), None)
        atm = min(group, key=lambda q: abs(q["strike"] - spot)) if spot else None
        out.append(
            {
                "expiration": expiration,
                "contracts": len(group),
                "volume": sum(q.get("volume") or 0 for q in group),
                "open_interest": sum(q.get("open_interest") or 0 for q in group),
                "atm_strike": atm["strike"] if atm else None,
                "atm_iv": (atm.get("iv_computed") or atm.get("iv_source")) if atm else None,
            }
        )
    return out
