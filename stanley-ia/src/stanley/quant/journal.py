"""Trading Journal Engine: registro de operaciones, estadísticas y patrones de comportamiento.

- Lo que se calcula (resultado, riesgo, R, sesión) se calcula a partir de los datos
  introducidos.
- Lo que escribe el usuario (emociones, errores, comentarios) se guarda tal cual: es su
  registro.
- Los patrones se detectan con reglas explícitas y siempre muestran su evidencia: cuántas
  operaciones y cuáles.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from stanley.quant.sessions import sessions_of

DIMENSIONS = (
    "strategy",
    "instrument",
    "weekday",
    "hour",
    "session",
    "timeframe",
    "entry_type",
    "market_condition",
)
WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


class JournalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instrument: str = Field(min_length=1, max_length=40)
    ts: datetime
    direction: Literal["long", "short"]
    entry: float = Field(gt=0)
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    exit_price: float | None = Field(default=None, gt=0)
    quantity: float = Field(default=1.0, gt=0)
    point_value: float = Field(default=1.0, gt=0)
    fees: float = Field(default=0.0, ge=0)
    result: float | None = None  # si se da, prevalece (p. ej. el extracto del broker)
    session: str = Field(default="", max_length=20)
    strategy: str = Field(default="", max_length=120)
    timeframe: str = Field(default="", max_length=10)
    entry_type: str = Field(default="", max_length=60)
    market_condition: str = Field(default="", max_length=60)
    context: str = Field(default="", max_length=4000)
    emotions: list[str] = Field(default_factory=list, max_length=10)
    mistakes: list[str] = Field(default_factory=list, max_length=10)
    comments: str = Field(default="", max_length=4000)
    screenshots: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("ts")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("La fecha debe incluir la zona horaria (p. ej. 2024-05-02T15:31:00Z)")
        return value

    @field_validator("emotions", "mistakes")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        return sorted({v.strip().lower()[:40] for v in value if v.strip()})


def computed(entry: JournalIn) -> dict[str, Any]:
    """Riesgo, resultado y R a partir de los datos; la sesión, si no se indicó."""
    d = 1 if entry.direction == "long" else -1
    risk = (
        abs(entry.entry - entry.stop_loss) * entry.quantity * entry.point_value
        if entry.stop_loss is not None
        else None
    )
    result = entry.result
    if result is None and entry.exit_price is not None:
        result = (
            entry.exit_price - entry.entry
        ) * d * entry.quantity * entry.point_value - entry.fees
    session = (
        entry.session
        or ",".join(sessions_of(entry.ts, ["asia_tokyo", "london", "new_york_rth"]))
        or "fuera de sesión"
    )
    return {"risk": risk, "result": result, "session": session[:20]}


def r_multiple(row: dict[str, Any]) -> float | None:
    if row.get("result") is None or not row.get("risk"):
        return None
    return float(row["result"]) / float(row["risk"])


def _key(row: dict[str, Any], dimension: str) -> str:
    ts: datetime = row["ts"]
    if dimension == "weekday":
        return WEEKDAYS[ts.weekday()]
    if dimension == "hour":
        return f"{ts.hour:02d}:00 UTC"
    return str(row.get(dimension) or "(sin indicar)")


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [r for r in rows if r.get("result") is not None]
    results = [float(r["result"]) for r in closed]
    wins = [x for x in results if x > 0]
    losses = [x for x in results if x <= 0]
    rs = [x for x in (r_multiple(r) for r in closed) if x is not None]
    return {
        "trades": len(rows),
        "closed": len(closed),
        "net": sum(results),
        "win_rate_pct": 100 * len(wins) / len(closed) if closed else None,
        "profit_factor": sum(wins) / abs(sum(losses)) if losses and sum(losses) else None,
        "expectancy": statistics.fmean(results) if results else None,
        "avg_r": statistics.fmean(rs) if rs else None,
    }


def stats_by(rows: list[dict[str, Any]], dimension: str) -> list[dict[str, Any]]:
    if dimension not in DIMENSIONS:
        raise ValueError(f"Dimensión no válida. Opciones: {DIMENSIONS}")
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[_key(row, dimension)].append(row)
    out = [{"group": k} | summarize(v) for k, v in groups.items()]
    return sorted(out, key=lambda g: -(g["net"] or 0))


def patterns(rows: list[dict[str, Any]], *, revenge_minutes: int = 30) -> list[dict[str, Any]]:
    """Patrones de comportamiento con su evidencia."""
    ordered = sorted(rows, key=lambda r: r["ts"])
    found: list[dict[str, Any]] = []
    found += _mistakes(ordered)
    found += _emotions(ordered)
    found += _revenge(ordered, revenge_minutes)
    found += _risk_discipline(ordered)
    found += _overtrading(ordered)
    found += _weak_hours(ordered)
    return found


def _mistakes(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter(m for r in rows for m in r.get("mistakes", []))
    out = []
    for mistake, n in counts.most_common():
        if n < 2:
            continue
        members = [r for r in rows if mistake in r.get("mistakes", [])]
        cost = sum(float(r["result"]) for r in members if r.get("result") is not None)
        out.append(
            {
                "type": "error repetido",
                "detail": mistake,
                "occurrences": n,
                "net_result": cost,
                "trade_ids": [r["id"] for r in members][:20],
            }
        )
    return out


def _emotions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        for e in r.get("emotions", []):
            if r.get("result") is not None:
                by[e].append(float(r["result"]))
    overall = statistics.fmean(
        [float(r["result"]) for r in rows if r.get("result") is not None] or [0]
    )
    out = []
    for emotion, values in by.items():
        if len(values) >= 3 and statistics.fmean(values) < overall:
            out.append(
                {
                    "type": "emoción asociada a peores resultados",
                    "detail": emotion,
                    "occurrences": len(values),
                    "avg_result": statistics.fmean(values),
                    "overall_avg_result": overall,
                }
            )
    return out


def _revenge(rows: list[dict[str, Any]], minutes: int) -> list[dict[str, Any]]:
    hits = []
    for prev, cur in pairwise(rows):
        if (
            (prev.get("result") or 0) < 0
            and cur["ts"] - prev["ts"] <= timedelta(minutes=minutes)
            and cur["quantity"] > prev["quantity"]
        ):
            hits.append(cur)
    if not hits:
        return []
    net = sum(float(r["result"]) for r in hits if r.get("result") is not None)
    return [
        {
            "type": "posible operación de revancha",
            "detail": f"más tamaño en < {minutes} min tras una pérdida",
            "occurrences": len(hits),
            "net_result": net,
            "trade_ids": [r["id"] for r in hits][:20],
        }
    ]


def _risk_discipline(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    no_stop = [r for r in rows if r.get("stop_loss") is None]
    over = [
        r
        for r in rows
        if r.get("risk")
        and r.get("result") is not None
        and float(r["result"]) < -1.1 * float(r["risk"])
    ]
    out = []
    if no_stop:
        out.append(
            {
                "type": "operaciones sin stop",
                "occurrences": len(no_stop),
                "trade_ids": [r["id"] for r in no_stop][:20],
            }
        )
    if over:
        out.append(
            {
                "type": "pérdida mayor que el riesgo planificado",
                "detail": "más de 1,1 R de pérdida (stop movido, sin respetar o deslizamiento)",
                "occurrences": len(over),
                "trade_ids": [r["id"] for r in over][:20],
            }
        )
    return out


def _overtrading(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    per_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        per_day[r["ts"].date().isoformat()].append(r)
    if len(per_day) < 5:
        return []
    counts = sorted(len(v) for v in per_day.values())
    threshold = max(counts[int(0.9 * (len(counts) - 1))], 3)
    heavy = {d: v for d, v in per_day.items() if len(v) > threshold}
    if not heavy:
        return []
    net = sum(float(r["result"]) for v in heavy.values() for r in v if r.get("result") is not None)
    return [
        {
            "type": "posible sobreoperación",
            "detail": f"días con más de {threshold} operaciones",
            "occurrences": len(heavy),
            "days": sorted(heavy),
            "net_result": net,
        }
    ]


def _weak_hours(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for group in stats_by(rows, "hour"):
        if group["closed"] >= 5 and (group["expectancy"] or 0) < 0:
            out.append(
                {
                    "type": "franja horaria con esperanza negativa",
                    "detail": group["group"],
                    "occurrences": group["closed"],
                    "expectancy": group["expectancy"],
                }
            )
    return out


ALLOWED_IMAGES = {b"\x89PNG\r\n\x1a\n": ".png", b"\xff\xd8\xff": ".jpg"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def image_extension(data: bytes) -> str:
    """Solo PNG o JPEG reales (por su firma, no por el nombre) y de hasta 5 MB."""
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("La captura supera 5 MB")
    for magic, ext in ALLOWED_IMAGES.items():
        if data.startswith(magic):
            return ext
    raise ValueError("Solo se admiten capturas PNG o JPEG")
