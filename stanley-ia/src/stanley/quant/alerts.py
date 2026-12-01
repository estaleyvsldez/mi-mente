"""Alert Engine: condiciones configurables y alertas **con la evidencia que las activó**.

Las reglas se evalúan sobre los datos guardados cuando llegan datos nuevos (al importar) o a
petición. No hay alimentación en tiempo real conectada: una alerta llega cuando lo hacen los
datos. Cada alerta incluye la condición, el instante del dato y los valores que la cumplen.

| Tipo | Se activa cuando |
|---|---|
| ``expression`` | La condición (lenguaje seguro) es verdadera en la última barra |
| ``volume_spike`` | Volumen ≥ ``multiple`` × la media de ``lookback`` barras |
| ``structure_change`` | Hay una ruptura (BOS/CHoCH) en las últimas ``recent`` barras |
| ``level_proximity`` | El cierre está a ≤ ``ticks`` de un nivel |
| ``delta_extreme`` | El delta de la barra (si hay volumen agresor) supera ``z`` desviaciones |
| ``statistical`` | El rendimiento de la barra supera ``z`` desviaciones típicas |
| ``macro_event`` | Hay un evento del calendario en los próximos ``minutes`` minutos |

Canales: ``internal`` (interfaz) está operativo. ``telegram``, ``discord`` y ``email`` quedan
**pendientes**: necesitan credenciales que no están configuradas, y la entrega lo indica.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from stanley.quant import analysis
from stanley.quant.data import Bar
from stanley.quant.expressions import Context
from stanley.quant.macro import MacroEvent

KINDS = (
    "expression",
    "volume_spike",
    "structure_change",
    "level_proximity",
    "delta_extreme",
    "statistical",
    "macro_event",
)
CHANNELS = {
    "internal": "operativo",
    "telegram": "pendiente: requiere token de bot (no configurado)",
    "discord": "pendiente: requiere webhook (no configurado)",
    "email": "pendiente: requiere servidor SMTP (no configurado)",
}


class AlertRuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    kind: str = Field(pattern="^(" + "|".join(KINDS) + ")$")
    dataset_id: str | None = Field(default=None, max_length=36)
    params: dict[str, Any] = Field(default_factory=dict)
    channels: list[str] = Field(default_factory=lambda: ["internal"])


def deliver(channels: Sequence[str]) -> dict[str, str]:
    return {
        c: ("entregada" if c == "internal" else CHANNELS.get(c, "canal desconocido"))
        for c in channels
    }


def evaluate(
    kind: str,
    params: dict[str, Any],
    *,
    bars: Sequence[Bar] = (),
    tz: str = "UTC",
    events: Sequence[MacroEvent] = (),
    now: datetime | None = None,
    tick_size: float = 0.01,
) -> dict[str, Any] | None:
    """``None`` si no se cumple; si se cumple: condición, instante del dato y evidencia."""
    if kind == "macro_event":
        return _macro(params, events, now)
    if len(bars) < 2:
        return None
    handler = {
        "expression": _expression,
        "volume_spike": _volume,
        "structure_change": _structure,
        "level_proximity": _level,
        "delta_extreme": _delta,
        "statistical": _statistical,
    }[kind]
    found = handler(list(bars), params, tz, tick_size)
    if found is None:
        return None
    return found | {"data_ts": bars[-1].ts.isoformat()}


def _expression(bars: list[Bar], p: dict[str, Any], tz: str, _: float) -> dict[str, Any] | None:
    ctx = Context(bars, tz)
    condition = str(p.get("condition", ""))
    values = ctx.evaluate(condition)
    if not values[-1]:
        return None
    evidence: dict[str, Any] = {"close": bars[-1].close, "volume": bars[-1].volume}
    for name, expr in (p.get("show") or {}).items():
        evidence[name] = ctx.evaluate(str(expr))[-1]
    return {"condition": condition, "evidence": evidence}


def _volume(bars: list[Bar], p: dict[str, Any], tz: str, _: float) -> dict[str, Any] | None:
    lookback, multiple = int(p.get("lookback", 20)), float(p.get("multiple", 2.0))
    window = bars[-lookback - 1 : -1]
    if len(window) < lookback:
        return None
    avg = statistics.fmean(b.volume for b in window)
    last = bars[-1].volume
    if not avg or last < multiple * avg:
        return None
    return {
        "condition": f"volumen ≥ {multiple:g} × media de {lookback} barras",
        "evidence": {"volume": last, "average": avg, "ratio": last / avg},
    }


def _structure(bars: list[Bar], p: dict[str, Any], tz: str, _: float) -> dict[str, Any] | None:
    recent = int(p.get("recent", 1))
    result = analysis.structure(bars, int(p.get("strength", 3)))
    cutoff = bars[-recent].ts.isoformat()
    events = [e for e in result["events"] if e["ts"] >= cutoff]
    if not events:
        return None
    return {
        "condition": f"ruptura de estructura (BOS/CHoCH) en las últimas {recent} barras",
        "evidence": {"events": events, "criterion": result["criterion"]},
    }


def _level(bars: list[Bar], p: dict[str, Any], tz: str, tick: float) -> dict[str, Any] | None:
    level, ticks = float(p["level"]), float(p.get("ticks", 4))
    distance = abs(bars[-1].close - level)
    if distance > ticks * tick:
        return None
    return {
        "condition": f"cierre a ≤ {ticks:g} ticks de {level:g}",
        "evidence": {
            "close": bars[-1].close,
            "level": level,
            "distance": distance,
            "distance_ticks": distance / tick,
        },
    }


def _delta(bars: list[Bar], p: dict[str, Any], tz: str, _: float) -> dict[str, Any] | None:
    deltas = [
        b.ask_volume - b.bid_volume
        for b in bars
        if b.ask_volume is not None and b.bid_volume is not None
    ]
    if len(deltas) < 20 or bars[-1].ask_volume is None or bars[-1].bid_volume is None:
        return None  # los datos no traen volumen agresor por barra: no se puede evaluar
    z_limit = float(p.get("z", 3.0))
    history = deltas[:-1]
    sd = statistics.pstdev(history)
    z = (deltas[-1] - statistics.fmean(history)) / sd if sd else 0.0
    if abs(z) < z_limit:
        return None
    return {
        "condition": f"|delta| ≥ {z_limit:g} desviaciones típicas",
        "evidence": {
            "delta": deltas[-1],
            "z": z,
            "samples": len(history),
            "basis": "volumen agresor por barra de la fuente (observado)",
        },
    }


def _statistical(bars: list[Bar], p: dict[str, Any], tz: str, _: float) -> dict[str, Any] | None:
    lookback, z_limit = int(p.get("lookback", 100)), float(p.get("z", 3.0))
    rets = analysis.log_returns(bars[-lookback - 1 :])
    if len(rets) < 20:
        return None
    history = rets[:-1]
    sd = statistics.pstdev(history)
    z = (rets[-1] - statistics.fmean(history)) / sd if sd else 0.0
    if abs(z) < z_limit or math.isnan(z):
        return None
    return {
        "condition": f"rendimiento de la barra a ≥ {z_limit:g} desviaciones típicas",
        "evidence": {"return_bps": rets[-1] * 1e4, "z": z, "samples": len(history)},
    }


def _macro(
    p: dict[str, Any], events: Sequence[MacroEvent], now: datetime | None
) -> dict[str, Any] | None:
    if now is None:
        return None
    minutes = int(p.get("minutes", 30))
    codes = {c.upper() for c in p.get("codes", [])}
    soon = [
        e
        for e in events
        if now <= e.ts <= now + timedelta(minutes=minutes) and (not codes or e.code in codes)
    ]
    if not soon:
        return None
    return {
        "condition": f"evento macro en los próximos {minutes} min",
        "evidence": {"events": [e.as_dict() for e in soon]},
        "data_ts": soon[0].ts.isoformat(),
    }
