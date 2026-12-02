"""Proveedores por red (Yahoo Finance y Dukascopy).

Sin red: transporte simulado que devuelve respuestas REALES grabadas en ``fixtures/``
(Yahoo: SPY diario y EURUSD=X horario de noviembre de 2026; Dukascopy: EURUSD, 3-jun-2024 12h).
Con red (opcional, ``STANLEY_LIVE_NET=1``): las mismas descargas contra los servidores reales.
"""

from __future__ import annotations

import lzma
import os
import struct
from datetime import UTC, datetime
from pathlib import Path

import pytest

from stanley.quant.feeds import (
    DUKASCOPY_HOST,
    MAX_DUKASCOPY_HOURS,
    FeedError,
    Feeds,
    decode_bi5,
    dukascopy_scale,
)
from stanley.router.transport import HttpResult, TransportError

FIXTURES = Path(__file__).parent / "fixtures"
SPY = (FIXTURES / "yahoo_spy_1d.json").read_bytes()
EURUSD_1H = (FIXTURES / "yahoo_eurusd_1h.json").read_bytes()
BI5 = (FIXTURES / "dukascopy_eurusd_2024-06-03_12h.bi5").read_bytes()
NOW = datetime(2026, 12, 2, tzinfo=UTC)
NOV = {"start": datetime(2026, 11, 1, tzinfo=UTC), "end": datetime(2026, 12, 1, tzinfo=UTC)}


class Fake:
    """Responde por orden; un elemento ``Exception`` simula un corte de conexión."""

    def __init__(self, *responses: tuple[int, bytes] | Exception) -> None:
        self.responses = list(responses)
        self.urls: list[str] = []

    def request(self, method: str, url: str, **_: object) -> HttpResult:
        self.urls.append(url)
        item = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(item, Exception):
            raise item
        return HttpResult(item[0], {}, item[1], 1.0)


def feeds(*responses: tuple[int, bytes] | Exception, now: datetime = NOW) -> tuple[Feeds, Fake]:
    fake = Fake(*responses)
    pauses: list[float] = []
    return Feeds(fake, clock=lambda: now, sleep=pauses.append), fake


# --- Yahoo Finance ---------------------------------------------------------------------------
def test_yahoo_daily_bars_are_validated_like_a_file() -> None:
    f, fake = feeds((200, SPY))
    got = f.yahoo_bars("SPY", timeframe="1d", **NOV)
    assert got.kind == "bars"
    assert len(got.items) == 19
    assert got.quality.score == 100
    assert got.quality.timeframe == "1d"
    first = got.items[0]
    assert first.ts == datetime(2026, 11, 2, 14, 30, tzinfo=UTC)  # apertura de NYSE en UTC
    assert first.low <= min(first.open, first.close) <= max(first.open, first.close) <= first.high
    assert got.freshness == "delayed"
    assert got.info["exchange_timezone"] == "America/New_York"
    assert any("retrasados" in n for n in got.quality.notes)
    assert "interval=1d" in fake.urls[0]
    assert "period1=1793491200" in fake.urls[0]


def test_same_data_has_the_same_fingerprint_even_if_yahoo_changes_its_header() -> None:
    """Regresión (demostración real): Yahoo cambia ``meta`` (precio y hora actuales) en cada
    respuesta; la huella era la de la respuesta y la misma descarga se guardaba dos veces."""
    changed = SPY.replace(b'"regularMarketTime":', b'"regularMarketTime":1')
    assert changed != SPY
    first = feeds((200, SPY))[0].yahoo_bars("SPY", timeframe="1d", **NOV)
    again = feeds((200, changed))[0].yahoo_bars("SPY", timeframe="1d", **NOV)
    assert first.sha256 == again.sha256
    assert feeds((200, SPY))[0].yahoo_bars("QQQ", timeframe="1d", **NOV).sha256 != first.sha256


def test_yahoo_empty_rows_are_rejected_with_their_reason_and_fx_has_no_volume() -> None:
    f, _ = feeds((200, EURUSD_1H))
    got = f.yahoo_bars("EURUSD=X", timeframe="1h", **NOV)
    assert len(got.items) == 48
    assert got.quality.rejected == {"barra vacía en la fuente": 1}  # null en la respuesta real
    assert got.quality.rows_read == 49
    assert any("no publica volumen" in n for n in got.quality.notes)
    assert all(b.volume == 0 for b in got.items)


def test_yahoo_bar_still_forming_is_dropped() -> None:
    last = max(
        b.ts for b in feeds((200, EURUSD_1H))[0].yahoo_bars("EURUSD=X", timeframe="1h", **NOV).items
    )
    f, _ = feeds((200, EURUSD_1H), now=last.replace(minute=30))  # a mitad de la última barra
    got = f.yahoo_bars("EURUSD=X", timeframe="1h", **NOV)
    # la última barra cerrada y la siguiente (vacía en la respuesta real) aún no han terminado
    assert got.quality.rejected["barra en formación"] == 2
    assert max(b.ts for b in got.items) < last


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (
            422,
            b'{"chart":{"result":null,"error":{"code":"Unprocessable Entity","description":'
            b'"1m data not available for startTime=1 and endTime=2. The requested range must '
            b'be within the last 30 days."}}}',
            "within the last 30 days",
        ),
        (
            404,
            b'{"chart":{"result":null,"error":{"code":"Not Found","description":'
            b'"No data found, symbol may be delisted"}}}',
            "symbol may be delisted",
        ),
        (200, b"<html>captcha</html>", "no reconocida"),
    ],
)
def test_yahoo_errors_are_shown_as_yahoo_says_them(status: int, body: bytes, message: str) -> None:
    f, _ = feeds((status, body))
    with pytest.raises(FeedError, match=message):
        f.yahoo_bars("SPY", timeframe="1m", **NOV)


@pytest.mark.parametrize(
    ("symbol", "timeframe"), [("SPY/../x", "1d"), ("SPY", "1w"), ("SPY?x=1", "1d"), ("", "1d")]
)
def test_invalid_requests_never_reach_the_network(symbol: str, timeframe: str) -> None:
    f, fake = feeds((200, SPY))
    with pytest.raises(FeedError):
        f.yahoo_bars(symbol, timeframe=timeframe, **NOV)
    assert fake.urls == []


def test_retries_connection_drops_and_server_errors_then_gives_up() -> None:
    drop = TransportError("connection", "No se pudo conectar: reset")
    f, fake = feeds(drop, (503, b""), (200, SPY))
    assert len(f.yahoo_bars("SPY", timeframe="1d", **NOV).items) == 19
    assert len(fake.urls) == 3
    f, fake = feeds(drop)
    with pytest.raises(FeedError, match="no respondió tras 3 intentos"):
        f.yahoo_bars("SPY", timeframe="1d", **NOV)


# --- Dukascopy ------------------------------------------------------------------------------
HOUR = {"start": datetime(2024, 6, 3, 12, tzinfo=UTC), "end": datetime(2024, 6, 3, 13, tzinfo=UTC)}


def test_dukascopy_real_hour_decodes_to_valid_quotes() -> None:
    f, fake = feeds((200, BI5))
    got = f.dukascopy_ticks("eurusd", **HOUR)
    # el mes de la URL empieza en 0: junio → 05
    assert fake.urls == [f"https://{DUKASCOPY_HOST}/datafeed/EURUSD/2024/05/03/12h_ticks.bi5"]
    assert got.kind == "ticks"
    assert len(got.items) == 3260
    assert got.quality.score == 100
    first = got.items[0]
    assert first.ts == datetime(2024, 6, 3, 12, 0, 0, 51000, tzinfo=UTC)
    assert (first.bid, first.ask) == (1.08433, 1.08435)
    assert all(t.bid is not None and t.ask is not None for t in got.items)
    assert all(t.bid <= t.price <= t.ask for t in got.items)  # type: ignore[operator]
    # contraste independiente: rango diario de Yahoo para EURUSD=X el 3-jun-2024: 1,0828-1,0891
    assert all(1.0828 <= t.price <= 1.0891 for t in got.items)
    assert all(t.side is None for t in got.items)
    assert any("NO operaciones" in n for n in got.quality.notes)
    assert got.freshness == "historical"


def test_dukascopy_missing_and_empty_hours() -> None:
    three = {"start": HOUR["start"], "end": datetime(2024, 6, 3, 15, tzinfo=UTC)}
    f, fake = feeds((200, BI5), (404, b""), (200, b""))
    got = f.dukascopy_ticks("EURUSD", **three)
    assert len(fake.urls) == 3
    assert len(got.items) == 3260
    assert any("2 de 3 horas sin ticks" in n for n in got.quality.notes)
    f, _ = feeds((200, b""))
    with pytest.raises(FeedError, match="fin de semana"):
        f.dukascopy_ticks("EURUSD", **HOUR)
    f, _ = feeds((404, b""))
    with pytest.raises(FeedError, match="no tiene EURUSD"):
        f.dukascopy_ticks("EURUSD", **HOUR)


def test_dukascopy_limits_and_corrupt_files() -> None:
    f, fake = feeds((200, BI5))
    too_long = {"start": HOUR["start"], "end": datetime(2024, 6, 7, tzinfo=UTC)}
    with pytest.raises(FeedError, match=f"Máximo {MAX_DUKASCOPY_HOURS} horas"):
        f.dukascopy_ticks("EURUSD", **too_long)
    open_hour = {"start": NOW.replace(hour=0), "end": NOW.replace(hour=1, minute=30)}
    with pytest.raises(FeedError, match="horas ya cerradas"):
        f.dukascopy_ticks("EURUSD", **open_hour)
    with pytest.raises(FeedError, match="no válido"):
        f.dukascopy_ticks("EUR/USD", **HOUR)
    assert fake.urls == []
    f, _ = feeds((200, b"no es lzma"))
    with pytest.raises(FeedError, match="dañado"):
        f.dukascopy_ticks("EURUSD", **HOUR)
    with pytest.raises(FeedError, match="tamaño inesperado"):
        decode_bi5(lzma.compress(b"x" * 21))


def test_price_scale_is_known_for_fx_and_never_guessed_otherwise() -> None:
    assert dukascopy_scale("EURUSD") == 100_000
    assert dukascopy_scale("USDJPY") == 1_000  # verificado en vivo: 156,69-156,94 el 3-jun-2024
    for metal_or_index in ("XAGUSD", "USA500", "BRENTX", "ABCDEF"):
        with pytest.raises(FeedError, match="price_scale"):
            dukascopy_scale(metal_or_index)
    with pytest.raises(FeedError, match="price_scale"):
        dukascopy_scale("XAUUSD")
    record = lzma.compress(struct.pack(">IIIff", 10, 2_350_250, 2_350_100, 1.0, 1.0))
    f, _ = feeds((200, record))
    got = f.dukascopy_ticks("XAUUSD", price_scale=1000, **HOUR)
    assert (got.items[0].bid, got.items[0].ask) == (2350.1, 2350.25)


# --- red real (opcional) ----------------------------------------------------------------------
live = pytest.mark.skipif(
    os.environ.get("STANLEY_LIVE_NET") != "1",
    reason="Descarga real opcional: STANLEY_LIVE_NET=1 (necesita red hacia Yahoo y Dukascopy)",
)


@live
def test_live_yahoo() -> None:
    bars = Feeds().yahoo_bars("SPY", timeframe="1d", **NOV)
    assert len(bars.items) >= 15
    assert bars.quality.score >= 95


@live
def test_live_dukascopy() -> None:
    """Su servidor corta conexiones de forma intermitente desde algunas redes: si falla, el
    error dice «no respondió tras 3 intentos» (nunca datos inventados)."""
    ticks = Feeds().dukascopy_ticks("EURUSD", **HOUR)
    assert len(ticks.items) == 3260  # el histórico no cambia: el mismo archivo que el grabado
