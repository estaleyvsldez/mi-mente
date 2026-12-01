"""Macro Engine: calendario económico **importado de fuentes identificables** y reacción del
mercado a los eventos.

- Nunca se inventan fechas ni resultados. Cada evento se guarda con su **fuente**: la del archivo
  o, si se da, la de cada fila.
- Si falta el resultado (``actual``), se deja vacío: no se rellena.
- El estudio de reacción mide la variación del precio tras cada evento frente a una línea base.
  La línea base son las mismas horas en días sin ese evento.
  - Es una **asociación**.
  - Con pocos eventos, la incertidumbre es grande y así se informa.
"""

from __future__ import annotations

import bisect
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from stanley.quant import stats
from stanley.quant.data import Bar, DataError, _mapping, _num, parse_timestamp, read_rows, zone

KNOWN = {
    "CPI": "Índice de precios al consumo",
    "PPI": "Índice de precios de producción",
    "NFP": "Nóminas no agrícolas",
    "FOMC": "Decisión de tipos de la Reserva Federal",
    "RATE": "Decisión de tipos",
    "UNEMPLOYMENT": "Tasa de desempleo",
    "GDP": "PIB",
    "PCE": "Deflactor del gasto en consumo",
    "RETAIL": "Ventas minoristas",
    "ISM": "ISM",
    "JOBLESS": "Peticiones de desempleo",
    "YIELD": "Rendimiento de bonos",
}


@dataclass(frozen=True)
class MacroEvent:
    code: str
    title: str
    country: str
    ts: datetime
    actual: float | None
    forecast: float | None
    previous: float | None
    unit: str
    importance: int
    source: str

    @property
    def surprise(self) -> float | None:
        if self.actual is None or self.forecast is None:
            return None
        return self.actual - self.forecast

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "title": self.title,
            "country": self.country,
            "ts": self.ts.isoformat(),
            "actual": self.actual,
            "forecast": self.forecast,
            "previous": self.previous,
            "unit": self.unit,
            "importance": self.importance,
            "source": self.source,
            "surprise": self.surprise,
        }


def parse_calendar(
    raw: bytes, *, timezone: str, default_source: str
) -> tuple[list[MacroEvent], dict[str, Any]]:
    """CSV: event/code, datetime (o date+time), country, actual, forecast, previous, unit,
    importance, source."""
    tz = zone(timezone)
    header, rows = read_rows(raw)
    if header is None:
        raise DataError("El calendario necesita cabecera (event, datetime, actual, forecast…)")
    lowered = [h.strip().lower() for h in header]
    names = (
        "event",
        "code",
        "title",
        "country",
        "actual",
        "forecast",
        "previous",
        "unit",
        "importance",
        "source",
    )
    col: dict[str, int] = {name: lowered.index(name) for name in names if name in lowered}
    col |= _mapping(header, ("ts", "date", "time"))
    if not ("event" in col or "code" in col) or not ("ts" in col or "date" in col):
        raise DataError(f"Faltan columnas (event/code y fecha). Cabecera: {header}")
    events, rejected = [], []
    for i, row in enumerate(rows):
        try:
            events.append(_event(row, col, tz, default_source))
        except (ValueError, IndexError) as exc:
            rejected.append(f"línea {i + 2}: {exc}")
    if not default_source.strip() and any(not e.source for e in events):
        raise DataError("Cada evento necesita una fuente (columna source o fuente del archivo)")
    events.sort(key=lambda e: e.ts)
    return events, {"rows_read": len(rows), "accepted": len(events), "rejected": rejected[:20]}


def _event(row: list[str], col: dict[str, int], tz: Any, default_source: str) -> MacroEvent:
    def cell(name: str) -> str:
        return row[col[name]].strip() if name in col and col[name] < len(row) else ""

    def number(name: str) -> float | None:
        text = cell(name).replace("%", "").replace("K", "").replace("k", "")
        return _num(text) if text else None

    raw_ts = cell("ts") or f"{cell('date')} {cell('time')}".strip()
    code = (cell("code") or cell("event")).upper().replace(" ", "_")[:20]
    if not code:
        raise ValueError("evento sin código")
    return MacroEvent(
        code=code,
        title=cell("title") or cell("event") or KNOWN.get(code, code),
        country=(cell("country") or "US")[:10],
        ts=parse_timestamp(raw_ts, tz),
        actual=number("actual"),
        forecast=number("forecast"),
        previous=number("previous"),
        unit=cell("unit")[:20],
        importance=int(cell("importance") or 2),
        source=cell("source") or default_source,
    )


def upcoming(events: Sequence[MacroEvent], now: datetime, days: int = 7) -> list[dict[str, Any]]:
    end = now + timedelta(days=days)
    return [e.as_dict() for e in events if now <= e.ts <= end]


def _index_at_or_after(times: list[datetime], ts: datetime) -> int:
    return bisect.bisect_left(times, ts)


def reaction(
    bars: Sequence[Bar],
    events: Sequence[MacroEvent],
    *,
    horizons: Sequence[int] = (5, 15, 60),
    bar_seconds: int = 60,
) -> dict[str, Any]:
    """Rendimiento (pb) desde el cierre previo al evento hasta ``h`` barras después, frente a la
    misma ventana horaria en días sin el evento."""
    times = [b.ts for b in bars]
    event_days = {e.ts.date() for e in events}
    rows = []
    for e in events:
        i = _index_at_or_after(times, e.ts)
        if i == 0 or i >= len(bars) or (bars[i].ts - e.ts).total_seconds() > bar_seconds:
            continue  # sin barra en el instante del evento: no se mide
        base = bars[i - 1].close
        row: dict[str, Any] = {"event": e.as_dict()}
        for h in horizons:
            if i + h - 1 < len(bars):
                window = bars[i : i + h]
                row[f"ret_{h}_bps"] = (window[-1].close / base - 1) * 1e4
                row[f"range_{h}_bps"] = (
                    (max(b.high for b in window) - min(b.low for b in window)) / base * 1e4
                )
        rows.append(row)
    summary = {}
    for h in horizons:
        values = [r[f"ret_{h}_bps"] for r in rows if f"ret_{h}_bps" in r]
        abs_values = [abs(v) for v in values]
        baseline = _baseline(bars, events, event_days, h)
        test = (
            stats.welch(abs_values, baseline) if len(abs_values) > 1 and len(baseline) > 1 else {}
        )
        summary[f"{h}_bars"] = {
            "events": len(values),
            "mean_ret_bps": stats.mean(values) if values else None,
            "mean_abs_ret_bps": stats.mean(abs_values) if abs_values else None,
            "baseline_mean_abs_bps": stats.mean(baseline) if baseline else None,
            "baseline_samples": len(baseline),
            "p_value_abs_vs_baseline": test.get("p"),
            "surprise_correlation": _surprise_corr(rows, h),
        }
    return {
        "events_measured": len(rows),
        "events_total": len(events),
        "rows": rows[-100:],
        "summary": summary,
        "bar_seconds": bar_seconds,
        "limitations": [
            "Asociación, no causalidad: otros factores coinciden con los eventos",
            "Con menos de 30 eventos las estimaciones son muy inciertas",
            "La línea base usa las mismas horas en días sin evento",
        ],
    }


def _baseline(
    bars: Sequence[Bar], events: Sequence[MacroEvent], event_days: set[Any], h: int
) -> list[float]:
    slots = {(e.ts.hour, e.ts.minute) for e in events}
    out = []
    for i in range(1, len(bars) - h):
        b = bars[i]
        if b.ts.date() in event_days or (b.ts.hour, b.ts.minute) not in slots:
            continue
        out.append(abs(bars[i + h - 1].close / bars[i - 1].close - 1) * 1e4)
    return out


def _surprise_corr(rows: list[dict[str, Any]], h: int) -> dict[str, Any] | None:
    pairs = [
        (r["event"]["surprise"], r[f"ret_{h}_bps"])
        for r in rows
        if r["event"]["surprise"] is not None and f"ret_{h}_bps" in r
    ]
    if len(pairs) < 5:
        return None
    x, y = [p[0] for p in pairs], [p[1] for p in pairs]
    r = stats.pearson(x, y)
    if r is None:
        return None
    t = r * math.sqrt((len(pairs) - 2) / max(1e-12, 1 - r * r))
    return {
        "pearson": r,
        "n": len(pairs),
        "p": stats.t_two_sided(t, len(pairs) - 2),
        "spearman": stats.spearman(x, y),
    }


def median_or_none(values: Sequence[float]) -> float | None:
    return statistics.median(values) if values else None
