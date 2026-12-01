"""Sesiones financieras y multitemporalidad sin look-ahead.

Las sesiones se definen en la **hora local de su mercado**, así que los cambios de horario se
aplican solos. Los horarios predefinidos son convenciones habituales y se pueden configurar; no
sustituyen al calendario oficial de cada mercado (festivos, cierres anticipados).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from stanley.quant.data import Bar, DataError


@dataclass(frozen=True)
class Session:
    name: str
    tz: str
    start: time
    end: time

    def contains(self, ts: datetime) -> bool:
        local = ts.astimezone(ZoneInfo(self.tz)).time()
        if self.start <= self.end:
            return self.start <= local < self.end
        return local >= self.start or local < self.end  # cruza la medianoche

    def as_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "tz": self.tz,
            "start": self.start.isoformat("minutes"),
            "end": self.end.isoformat("minutes"),
        }


def _s(name: str, tz: str, start: str, end: str) -> Session:
    return Session(name, tz, time.fromisoformat(start), time.fromisoformat(end))


SESSIONS: dict[str, Session] = {
    s.name: s
    for s in (
        _s("asia_tokyo", "Asia/Tokyo", "09:00", "15:00"),
        _s("london", "Europe/London", "08:00", "16:30"),
        _s("new_york_rth", "America/New_York", "09:30", "16:00"),
        _s("globex_overnight", "America/New_York", "18:00", "09:30"),
        _s("fx_tokyo", "Asia/Tokyo", "09:00", "18:00"),
        _s("fx_london", "Europe/London", "08:00", "17:00"),
        _s("fx_new_york", "America/New_York", "08:00", "17:00"),
    )
}


def sessions_of(ts: datetime, names: list[str] | None = None) -> list[str]:
    chosen = [SESSIONS[n] for n in names] if names else list(SESSIONS.values())
    return [s.name for s in chosen if s.contains(ts)]


def trading_day(ts: datetime, tz: str, day_start: time = time(0, 0)) -> str:
    """Día de negociación: la fecha local tras desplazar el inicio de día (p. ej. 18:00 CME)."""
    local = ts.astimezone(ZoneInfo(tz))
    shift = timedelta(hours=day_start.hour, minutes=day_start.minute)
    if day_start != time(0, 0):
        return (local + (timedelta(days=1) - shift)).date().isoformat()
    return local.date().isoformat()


# --- remuestreo -------------------------------------------------------------------------------
@dataclass(frozen=True)
class Resampled:
    bars: list[Bar]
    ends: list[datetime]  # instante de cierre de cada barra superior (UTC)
    counts: list[int]  # barras inferiores agregadas (las incompletas se ven aquí)


def resample(
    bars: list[Bar], seconds: int, *, tz: str = "UTC", day_start: time = time(0, 0)
) -> Resampled:
    """Agrega barras a una temporalidad superior.

    - Intradía: cubos fijos alineados a la época UTC, salvo los que son múltiplo de un día.
    - Diario: días de negociación en la zona ``tz`` con su inicio de día.
    """
    if seconds <= 0:
        raise DataError("La temporalidad superior debe ser positiva")
    groups: dict[str, list[Bar]] = {}
    starts: dict[str, datetime] = {}
    ends: dict[str, datetime] = {}
    utc = ZoneInfo("UTC")
    for b in bars:
        if seconds >= 86400:
            key = trading_day(b.ts, tz, day_start)
            if key not in ends:
                ends[key] = _day_end(key, tz, day_start)
                previous = (datetime.fromisoformat(key) - timedelta(days=1)).date().isoformat()
                starts[key] = _day_end(previous, tz, day_start)  # días de 23/25 h incluidos
        else:
            bucket = int(b.ts.timestamp()) // seconds
            key = str(bucket)
            if key not in ends:
                starts[key] = datetime.fromtimestamp(bucket * seconds, utc)
                ends[key] = datetime.fromtimestamp((bucket + 1) * seconds, utc)
        groups.setdefault(key, []).append(b)
    out, out_ends, counts = [], [], []
    for key, group in groups.items():
        out.append(_merge(group, starts[key]))
        out_ends.append(ends[key])
        counts.append(len(group))
    return Resampled(out, out_ends, counts)


def _day_end(day: str, tz: str, day_start: time) -> datetime:
    zone = ZoneInfo(tz)
    base = datetime.fromisoformat(day).replace(tzinfo=zone)
    if day_start == time(0, 0):
        return (base + timedelta(days=1)).astimezone(ZoneInfo("UTC"))
    # el día D empieza el día anterior a la hora de inicio y termina el día D a esa hora
    return base.replace(hour=day_start.hour, minute=day_start.minute).astimezone(ZoneInfo("UTC"))


def _merge(group: list[Bar], start: datetime) -> Bar:
    bid = [b.bid_volume for b in group]
    ask = [b.ask_volume for b in group]
    return Bar(
        start,
        group[0].open,
        max(b.high for b in group),
        min(b.low for b in group),
        group[-1].close,
        sum(b.volume for b in group),
        sum(v for v in bid if v is not None) if all(v is not None for v in bid) else None,
        sum(v for v in ask if v is not None) if all(v is not None for v in ask) else None,
    )


def align_completed(
    lower: list[Bar], lower_seconds: int, higher: Resampled, values: list[Any]
) -> list[Any]:
    """Para cada barra inferior, el valor de la última barra superior **ya cerrada** cuando
    cierra la barra inferior (sin look-ahead)."""
    if len(values) != len(higher.bars):
        raise ValueError("values debe tener un valor por barra superior")
    out: list[Any] = []
    j = -1
    for b in lower:
        decision = b.ts + timedelta(seconds=lower_seconds)
        while j + 1 < len(higher.ends) and higher.ends[j + 1] <= decision:
            j += 1
        out.append(values[j] if j >= 0 else None)
    return out
