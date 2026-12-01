"""Market Data Engine: lectura, normalización y validación de datos de mercado.

Entrada: archivos CSV exportados por la plataforma, el broker o el proveedor del usuario.
- **Barras OHLCV**, con o sin cabecera, incluido el formato de NinjaTrader
  (``20240102 093000;o;h;l;c;v``).
- **Ticks** con precio, tamaño y, si existen, bid/ask y lado agresor.

Normalización:
- todas las marcas de tiempo pasan a **UTC** desde la zona horaria **declarada** de la fuente;
- las barras se etiquetan por su **inicio**; si la fuente marca el cierre, se corrige con la
  temporalidad;
- las horas inexistentes (cambio de horario) se rechazan;
- las ambiguas se cuentan y se avisan.

Validación (nada se corrige en silencio; todo queda en el informe de calidad):
- se rechazan los precios no positivos, el OHLC incoherente y los volúmenes negativos;
- se eliminan los duplicados idénticos; los conflictivos se rechazan;
- se ordenan las filas desordenadas;
- se informan los huecos (fin de semana, dentro del día, largos), los saltos anómalos (que se
  señalan, no se borran) y las barras sin volumen.

Nunca se rellenan datos que no existen.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_ROWS = 2_000_000


class DataError(ValueError):
    """Archivo o parámetros inválidos (el mensaje explica qué falta)."""


@dataclass(frozen=True, slots=True)
class Bar:
    ts: datetime  # inicio de la barra, UTC
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    bid_volume: float | None = None  # volumen agresor vendedor (si la fuente lo da)
    ask_volume: float | None = None  # volumen agresor comprador (si la fuente lo da)


@dataclass(frozen=True, slots=True)
class Tick:
    ts: datetime  # UTC
    price: float
    size: float
    bid: float | None = None
    ask: float | None = None
    side: str | None = None  # "buy"/"sell" OBSERVADO (agresor); None si la fuente no lo da


@dataclass
class QualityReport:
    rows_read: int = 0
    accepted: int = 0
    rejected: dict[str, int] = field(default_factory=dict)
    examples: list[str] = field(default_factory=list)
    duplicates_dropped: int = 0
    duplicate_conflicts: int = 0
    unsorted: bool = False
    ambiguous_times: int = 0
    timeframe: str = ""
    gaps: dict[str, Any] = field(default_factory=dict)
    outliers: list[dict[str, Any]] = field(default_factory=list)
    zero_volume: int = 0
    notes: list[str] = field(default_factory=list)

    def reject(self, reason: str, line: int | None, detail: str = "") -> None:
        self.rejected[reason] = self.rejected.get(reason, 0) + 1
        if len(self.examples) < 20:
            where = f"línea {line}: " if line else ""
            extra = f" ({detail})" if detail and detail != reason else ""
            self.examples.append(f"{where}{reason}{extra}")

    @property
    def score(self) -> int:
        """0-100: proporción aceptada, penalizada por conflictos, huecos largos y anomalías."""
        if not self.rows_read:
            return 0
        base = 100.0 * self.accepted / self.rows_read
        base -= min(20, self.duplicate_conflicts)
        base -= min(20, 2 * int(self.gaps.get("long", 0)))
        base -= min(10, len(self.outliers))
        return max(0, round(base))

    def as_dict(self) -> dict[str, Any]:
        return {
            "rows_read": self.rows_read,
            "accepted": self.accepted,
            "rejected": self.rejected,
            "examples": self.examples,
            "duplicates_dropped": self.duplicates_dropped,
            "duplicate_conflicts": self.duplicate_conflicts,
            "unsorted": self.unsorted,
            "ambiguous_times": self.ambiguous_times,
            "timeframe": self.timeframe,
            "gaps": self.gaps,
            "outliers": self.outliers,
            "zero_volume": self.zero_volume,
            "notes": self.notes,
            "score": self.score,
        }


# --- tiempo ----------------------------------------------------------------------------------
_FORMATS = (
    "%Y%m%d %H%M%S",
    "%Y%m%d %H%M",
    "%Y%m%d %H:%M:%S",
    "%Y%m%d",
    "%Y.%m.%d %H:%M:%S",
    "%Y.%m.%d %H:%M",
    "%Y.%m.%d",
)
_SLASH = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})(.*)$")
_TIMEFRAMES = (
    ("1s", 1),
    ("5s", 5),
    ("15s", 15),
    ("30s", 30),
    ("1m", 60),
    ("2m", 120),
    ("3m", 180),
    ("5m", 300),
    ("10m", 600),
    ("15m", 900),
    ("30m", 1800),
    ("1h", 3600),
    ("2h", 7200),
    ("4h", 14400),
    ("1d", 86400),
    ("1w", 604800),
)


def timeframe_seconds(timeframe: str) -> int:
    for name, seconds in _TIMEFRAMES:
        if name == timeframe:
            return seconds
    match = re.fullmatch(r"(\d+)([smhdw])", timeframe)
    if not match:
        raise DataError(f"Temporalidad no reconocida: {timeframe!r} (p. ej. 1m, 5m, 1h, 1d)")
    unit = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[match.group(2)]
    return int(match.group(1)) * unit


def timeframe_name(seconds: int) -> str:
    for name, value in _TIMEFRAMES:
        if value == seconds:
            return name
    for suffix, unit in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds % unit == 0:
            return f"{seconds // unit}{suffix}"
    return f"{seconds}s"


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DataError(f"Zona horaria desconocida: {name!r} (usa nombres IANA)") from exc


def _slash_date(raw: str, date_order: str | None) -> datetime | None:
    match = _SLASH.match(raw)
    if not match:
        return None
    a, b, year, rest = int(match.group(1)), int(match.group(2)), match.group(3), match.group(4)
    order = date_order
    if order is None:
        if a > 12 >= b:
            order = "dmy"
        elif b > 12 >= a:
            order = "mdy"
        else:
            raise DataError(f"Fecha ambigua {raw!r}: indica el orden con date_order='dmy' o 'mdy'")
    day, month = (a, b) if order == "dmy" else (b, a)
    time_part = rest.strip()
    base = f"{year}-{month:02d}-{day:02d}" + (f" {time_part}" if time_part else "")
    return datetime.fromisoformat(base)


def parse_timestamp(raw: str, tz: ZoneInfo, date_order: str | None = None) -> datetime:
    """Texto → datetime UTC. Lanza ValueError si no se puede interpretar."""
    text = raw.strip()
    if re.fullmatch(r"\d{10}(\.\d+)?|\d{13}", text):  # epoch en segundos o milisegundos
        value = float(text)
        return datetime.fromtimestamp(value / 1000 if len(text) == 13 else value, UTC)
    parsed = _slash_date(text, date_order)
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            for fmt in _FORMATS:
                try:
                    parsed = datetime.strptime(text, fmt)  # zona aplicada abajo
                    break
                except ValueError:
                    continue
    if parsed is None:
        raise ValueError(f"marca de tiempo no reconocida: {raw!r}")
    if parsed.tzinfo is not None:
        return parsed.astimezone(UTC)
    local = parsed.replace(tzinfo=tz)
    back = local.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
    if back != parsed:  # hora que no existe (adelanto de horario)
        raise ValueError(f"hora inexistente en {tz.key}: {raw!r}")
    return local.astimezone(UTC)


def is_ambiguous(ts_utc: datetime, tz: ZoneInfo) -> bool:
    local = ts_utc.astimezone(tz).replace(tzinfo=None)
    return (
        local.replace(tzinfo=tz, fold=0).utcoffset() != local.replace(tzinfo=tz, fold=1).utcoffset()
    )


# --- CSV -------------------------------------------------------------------------------------
ALIASES = {
    "ts": ("timestamp", "datetime", "date_time", "time_stamp", "fecha_hora", "gmt time"),
    "date": ("date", "fecha", "day"),
    "time": ("time", "hora"),
    "open": ("open", "o", "apertura", "abrir"),
    "high": ("high", "h", "max", "maximo", "máximo", "alto"),
    "low": ("low", "l", "min", "minimo", "mínimo", "bajo"),
    "close": ("close", "c", "cierre", "last", "ultimo", "último"),
    "volume": ("volume", "vol", "v", "volumen", "qty", "quantity", "size", "cantidad"),
    "bid_volume": ("bid_volume", "bidvolume", "bid_vol", "volume_bid", "sell_volume"),
    "ask_volume": ("ask_volume", "askvolume", "ask_vol", "volume_ask", "buy_volume"),
    "price": ("price", "precio", "last", "trade_price", "close"),
    "bid": ("bid", "bid_price"),
    "ask": ("ask", "ask_price", "offer"),
    "side": ("side", "aggressor", "lado", "agresor"),
}


def _sniff(text: str) -> csv.Dialect | type[csv.Dialect]:
    try:
        return csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        return csv.excel


def _numeric(cell: str) -> bool:
    try:
        float(cell.replace(",", "."))
    except ValueError:
        return False
    return True


def _mapping(header: list[str], wanted: tuple[str, ...]) -> dict[str, int]:
    normalized = [h.strip().lower().replace(" ", "_") for h in header]
    found: dict[str, int] = {}
    for key in wanted:
        for alias in ALIASES[key]:
            alias_key = alias.replace(" ", "_")
            if alias_key in normalized and normalized.index(alias_key) not in found.values():
                found[key] = normalized.index(alias_key)
                break
    return found


def _headerless_bars(width: int) -> dict[str, int]:
    if width == 6:  # NinjaTrader y similares: fecha-hora;o;h;l;c;v
        return {"ts": 0, "open": 1, "high": 2, "low": 3, "close": 4, "volume": 5}
    if width == 7:  # MetaTrader y similares: fecha,hora,o,h,l,c,v
        return {"date": 0, "time": 1, "open": 2, "high": 3, "low": 4, "close": 5, "volume": 6}
    if width == 5:
        return {"ts": 0, "open": 1, "high": 2, "low": 3, "close": 4}
    raise DataError(f"Archivo sin cabecera con {width} columnas: añade una cabecera")


def read_rows(raw: bytes) -> tuple[list[str] | None, list[list[str]]]:
    if not raw.strip():
        raise DataError("El archivo está vacío")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    rows = [r for r in csv.reader(io.StringIO(text), _sniff(text)) if any(c.strip() for c in r)]
    if len(rows) > MAX_ROWS:
        raise DataError(f"Demasiadas filas ({len(rows)}); máximo {MAX_ROWS}")
    first = rows[0]
    has_header = not all(_value_like(c) for c in first if c.strip())
    return (first, rows[1:]) if has_header else (None, rows)


_TIME_LIKE = re.compile(r"^\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?$")


def _value_like(cell: str) -> bool:
    """Número, fecha, hora o fecha-hora: lo que aparece en una fila de datos, no en una cabecera."""
    text = cell.strip()
    if _numeric(text) or _TIME_LIKE.match(text):
        return True
    return _numeric(
        text.replace(" ", "")
        .replace("-", "")
        .replace(":", "")
        .replace("/", "")
        .replace(".", "")
        .replace("T", "")
        .replace("Z", "")
        .replace("+", "")
    )


def _num(cell: str) -> float:
    value = float(cell.strip().replace(",", "."))
    if math.isnan(value) or math.isinf(value):
        raise ValueError("valor no finito")
    return value


def _optional(row: list[str], index: int | None) -> float | None:
    if index is None or index >= len(row) or not row[index].strip():
        return None
    return _num(row[index])


def _resolve_time_columns(cols: dict[str, int]) -> bool:
    """Una sola columna de fecha u hora (``date`` o ``time``) contiene la fecha y hora completas.

    Devuelve False si no hay ninguna forma de obtener el instante de cada fila.
    """
    if "ts" in cols:
        cols.pop("date", None)
        cols.pop("time", None)
        return True
    if {"date", "time"} <= cols.keys():
        return True
    for key in ("date", "time"):
        if key in cols:
            cols["ts"] = cols.pop(key)
            return True
    return False


def _timestamp(row: list[str], cols: dict[str, int], tz: ZoneInfo, order: str | None) -> datetime:
    if "ts" in cols:
        return parse_timestamp(row[cols["ts"]], tz, order)
    return parse_timestamp(f"{row[cols['date']].strip()} {row[cols['time']].strip()}", tz, order)


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


# --- barras ----------------------------------------------------------------------------------
def _bar_from(row: list[str], cols: dict[str, int], tz: ZoneInfo, order: str | None) -> Bar:
    ts = _timestamp(row, cols, tz, order)
    o, h, lo, c = (_num(row[cols[k]]) for k in ("open", "high", "low", "close"))
    volume = _optional(row, cols.get("volume")) or 0.0
    bar = Bar(
        ts,
        o,
        h,
        lo,
        c,
        volume,
        _optional(row, cols.get("bid_volume")),
        _optional(row, cols.get("ask_volume")),
    )
    if min(o, h, lo, c) <= 0:
        raise ValueError("precio no positivo")
    if h < max(o, c, lo) or lo > min(o, c, h):
        raise ValueError("OHLC incoherente")
    if volume < 0 or (bar.bid_volume or 0) < 0 or (bar.ask_volume or 0) < 0:
        raise ValueError("volumen negativo")
    return bar


def parse_bars(
    raw: bytes,
    *,
    timezone: str,
    label: str = "start",
    timeframe: str | None = None,
    date_order: str | None = None,
) -> tuple[list[Bar], QualityReport]:
    """CSV de barras → barras UTC (inicio de barra), ordenadas y sin duplicados + informe."""
    if label not in ("start", "end"):
        raise DataError("label debe ser 'start' o 'end' (qué instante marca la fuente)")
    tz = zone(timezone)
    header, rows = read_rows(raw)
    cols = (
        _mapping(
            header,
            (
                "ts",
                "date",
                "time",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "bid_volume",
                "ask_volume",
            ),
        )
        if header
        else _headerless_bars(len(rows[0]))
    )
    missing = [k for k in ("open", "high", "low", "close") if k not in cols]
    if not _resolve_time_columns(cols):
        missing.append("fecha/hora")
    if missing:
        raise DataError(f"Faltan columnas: {missing}. Cabecera: {header}")
    report = QualityReport(rows_read=len(rows))
    bars: list[Bar] = []
    offset = 2 if header else 1
    for i, row in enumerate(rows):
        try:
            bars.append(_bar_from(row, cols, tz, date_order))
        except (ValueError, IndexError) as exc:
            if isinstance(exc, DataError):
                raise
            report.reject(_reason(exc), i + offset, str(exc)[:80])
    bars = _dedupe_bars(bars, report)
    seconds = timeframe_seconds(timeframe) if timeframe else infer_seconds([b.ts for b in bars])
    report.timeframe = timeframe_name(seconds) if seconds else ""
    if label == "end" and seconds:
        bars = [_shift(b, -seconds) for b in bars]
        report.notes.append("Marcas de cierre convertidas a inicio de barra")
    report.ambiguous_times = sum(is_ambiguous(b.ts, tz) for b in bars)
    if report.ambiguous_times:
        report.notes.append(
            f"{report.ambiguous_times} horas ambiguas por el cambio de horario (se usa la primera)"
        )
    report.accepted = len(bars)
    report.gaps = gap_report([b.ts for b in bars], seconds, tz)
    report.outliers = outliers(bars)
    report.zero_volume = sum(1 for b in bars if b.volume == 0)
    return bars, report


def _reason(exc: Exception) -> str:
    text = str(exc)
    for key in (
        "OHLC incoherente",
        "precio no positivo",
        "volumen negativo",
        "hora inexistente",
        "marca de tiempo",
        "no finito",
    ):
        if key in text:
            return key
    return "valor no numérico o columna ausente"


def _shift(bar: Bar, seconds: int) -> Bar:
    return Bar(
        bar.ts + timedelta(seconds=seconds),
        bar.open,
        bar.high,
        bar.low,
        bar.close,
        bar.volume,
        bar.bid_volume,
        bar.ask_volume,
    )


def _dedupe_bars(bars: list[Bar], report: QualityReport) -> list[Bar]:
    if any(b.ts > a.ts for a, b in zip(bars[1:], bars, strict=False)):
        report.unsorted = True
        report.notes.append("Filas desordenadas: se ordenaron por tiempo")
    by_ts: dict[datetime, Bar] = {}
    conflicted: set[datetime] = set()
    for bar in sorted(bars, key=lambda b: b.ts):
        existing = by_ts.get(bar.ts)
        if existing is None:
            by_ts[bar.ts] = bar
        elif existing == bar:
            report.duplicates_dropped += 1
        else:
            conflicted.add(bar.ts)
            report.duplicate_conflicts += 1
    for ts in conflicted:  # dos barras distintas para el mismo instante: no se elige ninguna
        del by_ts[ts]
        report.reject("duplicado con valores distintos", None, ts.isoformat())
    return list(by_ts.values())


def infer_seconds(times: list[datetime]) -> int:
    diffs = [int((b - a).total_seconds()) for a, b in pairwise(times)]
    diffs = [d for d in diffs if d > 0]
    if not diffs:
        return 0
    return Counter(diffs).most_common(1)[0][0]


def gap_report(times: list[datetime], seconds: int, tz: ZoneInfo) -> dict[str, Any]:
    """Huecos mayores que la temporalidad, clasificados (no se rellenan)."""
    if not seconds or len(times) < 2:
        return {}
    kinds: Counter[str] = Counter()
    largest: list[tuple[float, datetime, datetime]] = []
    missing = 0
    step = timedelta(seconds=seconds)
    for a, b in pairwise(times):
        if b - a <= step:
            continue
        kind = _gap_kind(a, b, seconds, tz)
        kinds[kind] += 1
        if kind != "fin de semana":
            missing += int((b - a) / step) - 1
        largest.append(((b - a).total_seconds(), a, b))
    largest.sort(reverse=True)
    return {
        "count": sum(kinds.values()),
        "by_kind": dict(kinds),
        "long": kinds.get("largo (posible falta de datos)", 0),
        "missing_intervals_excl_weekends": missing,
        "largest": [
            {"from": a.isoformat(), "to": b.isoformat(), "hours": round(s / 3600, 2)}
            for s, a, b in largest[:10]
        ],
    }


def _gap_kind(a: datetime, b: datetime, seconds: int, tz: ZoneInfo) -> str:
    la, lb = a.astimezone(tz), b.astimezone(tz)
    days = (lb.date() - la.date()).days
    weekend = (
        any((la.date() + timedelta(days=k)).weekday() >= 5 for k in range(1, max(days, 0) + 1))
        or la.weekday() >= 5
    )
    if weekend and days <= 4:
        return "fin de semana"
    if seconds >= 86400:
        return "día sin datos (festivo o falta)" if days <= 2 else "largo (posible falta de datos)"
    if days == 0:
        return "dentro del día"
    if days == 1:
        return "entre sesiones"
    return "largo (posible falta de datos)"


def outliers(bars: list[Bar], threshold: float = 12.0) -> list[dict[str, Any]]:
    """Saltos de cierre extremos frente a la desviación absoluta mediana (se señalan)."""
    if len(bars) < 30:
        return []
    returns = [math.log(b.close / a.close) for a, b in pairwise(bars)]
    mad = statistics.median(abs(r) for r in returns) or 1e-12
    found = [
        {"ts": bars[i + 1].ts.isoformat(), "log_return": round(r, 6), "x_mad": round(abs(r) / mad)}
        for i, r in enumerate(returns)
        if abs(r) / mad > threshold
    ]
    return found[:50]


# --- ticks -----------------------------------------------------------------------------------
_SIDES = {"buy": "buy", "b": "buy", "1": "buy", "sell": "sell", "s": "sell", "-1": "sell"}


def _tick_from(row: list[str], cols: dict[str, int], tz: ZoneInfo, order: str | None) -> Tick:
    ts = _timestamp(row, cols, tz, order)
    price = _num(row[cols["price"]])
    size = _num(row[cols["size"]]) if "size" in cols else 1.0
    bid, ask = _optional(row, cols.get("bid")), _optional(row, cols.get("ask"))
    side = None
    if "side" in cols and cols["side"] < len(row) and row[cols["side"]].strip():
        side = _SIDES.get(row[cols["side"]].strip().lower())
        if side is None:
            raise ValueError(f"lado agresor desconocido: {row[cols['side']]!r}")
    if price <= 0 or size <= 0:
        raise ValueError("precio no positivo")
    if bid is not None and ask is not None and bid > ask:
        raise ValueError("cotización cruzada (bid > ask)")
    return Tick(ts, price, size, bid, ask, side)


def parse_ticks(
    raw: bytes, *, timezone: str, date_order: str | None = None
) -> tuple[list[Tick], QualityReport]:
    tz = zone(timezone)
    header, rows = read_rows(raw)
    if header is None:
        raise DataError("Los ticks necesitan cabecera (timestamp, price, size, bid, ask, side)")
    cols = _mapping(header, ("ts", "date", "time", "price", "bid", "ask", "side"))
    size_cols = _mapping(header, ("volume",))
    if "volume" in size_cols:
        cols["size"] = size_cols["volume"]
    if not _resolve_time_columns(cols) or "price" not in cols:
        raise DataError(f"Faltan columnas de ticks (fecha/hora y precio). Cabecera: {header}")
    report = QualityReport(rows_read=len(rows))
    ticks: list[Tick] = []
    for i, row in enumerate(rows):
        try:
            ticks.append(_tick_from(row, cols, tz, date_order))
        except (ValueError, IndexError) as exc:
            if isinstance(exc, DataError):
                raise
            report.reject(
                _reason(exc) if "cruzada" not in str(exc) else "cotización cruzada",
                i + 2,
                str(exc)[:80],
            )
    if any(b.ts < a.ts for a, b in pairwise(ticks)):
        report.unsorted = True
        report.notes.append("Ticks desordenados: se ordenaron por tiempo (orden estable)")
        ticks.sort(key=lambda t: t.ts)
    identical = len(ticks) - len(set(ticks))
    if identical:  # varias operaciones iguales en el mismo instante son posibles: no se borran
        report.notes.append(f"{identical} ticks idénticos a otro (posibles operaciones repetidas)")
    outside = sum(
        1
        for t in ticks
        if t.bid is not None and t.ask is not None and not t.bid <= t.price <= t.ask
    )
    if outside:
        report.notes.append(f"{outside} operaciones fuera del bid/ask registrado")
    observed = sum(1 for t in ticks if t.side)
    report.notes.append(
        f"Lado agresor observado en {observed} de {len(ticks)} ticks"
        + ("" if observed == len(ticks) else "; el resto solo admite clasificación inferida")
    )
    report.accepted = len(ticks)
    return ticks, report
