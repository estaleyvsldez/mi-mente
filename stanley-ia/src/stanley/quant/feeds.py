"""Proveedores de datos por red: Yahoo Finance (barras) y Dukascopy (ticks históricos FX).

Cada respuesta se convierte a CSV y pasa por la MISMA validación que un archivo del usuario
(:func:`parse_bars`/:func:`parse_ticks`): duplicados, huecos, valores anómalos, filas vacías…
El informe de calidad dice qué se rechazó y por qué. Nada se rellena ni se interpola.

- **Yahoo Finance** (``query1/query2.finance.yahoo.com``, API de gráficos ``v8/finance/chart``):
  barras de acciones, ETF, índices, futuros y divisas. Datos **retrasados** (el retraso
  depende del mercado). Los límites de rango por temporalidad los decide Yahoo: si una petición
  no es válida, se muestra su mensaje tal cual. La barra que aún se está formando se descarta.
  Uso: API no oficial y sin clave; sus condiciones permiten uso personal, no redistribución.
- **Dukascopy** (``datafeed.dukascopy.com``): ticks históricos de cotización por hora (archivo
  ``.bi5``: LZMA con registros de 20 bytes). Son **cotizaciones bid/ask, no operaciones**: el
  precio guardado es el punto medio y el «volumen» de Dukascopy es liquidez ofrecida, así que el
  order flow sobre estos datos no mide agresión real (se indica en el informe).

El transporte es el del MODEL ROUTER (biblioteca estándar, respuesta limitada a 8 MB); las
pruebas inyectan uno simulado con respuestas reales grabadas.
"""

from __future__ import annotations

import hashlib
import json
import lzma
import re
import struct
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from stanley.quant.data import (
    Bar,
    DataError,
    QualityReport,
    Tick,
    parse_bars,
    parse_ticks,
    timeframe_seconds,
)
from stanley.router.transport import HttpTransport, TransportError, UrllibTransport

YAHOO_HOST = "query1.finance.yahoo.com"
DUKASCOPY_HOST = "datafeed.dukascopy.com"
TIMEOUT_S = 30.0
RETRIES = 3  # cortes de conexión y errores 5xx (la red y los servidores fallan a veces)

# Temporalidades de STANLEY → intervalo de Yahoo (solo las de duración fija)
YAHOO_INTERVALS = {"1m": "1m", "2m": "2m", "5m": "5m", "15m": "15m", "30m": "30m", "1h": "60m"}
YAHOO_INTERVALS |= {"1d": "1d"}
MAX_DUKASCOPY_HOURS = 72  # una petición por hora: se acota para no saturar al proveedor

_YAHOO_SYMBOL = re.compile(r"^[A-Za-z0-9.^=\-]{1,24}$")
_DUKA_SYMBOL = re.compile(r"^[A-Z0-9]{3,12}$")
_FX = re.compile(r"^[A-Z]{6}$")
# Monedas (ISO 4217) de los pares de Dukascopy. Los metales (XAU, XAG…) NO son divisas aquí:
# tienen otra escala, y tratarlos como tales daría precios 100 veces menores.
CURRENCIES = frozenset(
    {
        *("USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "SEK", "NOK"),
        *("DKK", "PLN", "HUF", "CZK", "TRY", "ZAR", "MXN", "SGD", "HKD", "CNH"),
    }
)
_RECORD = struct.Struct(">IIIff")  # ms desde la hora, ask, bid (en puntos), vol. ask, vol. bid


class FeedError(DataError):
    """El proveedor no respondió o no hay datos válidos (el mensaje dice por qué)."""


@dataclass
class FeedResult:
    kind: str  # bars | ticks
    items: list[Bar] | list[Tick]
    quality: QualityReport
    source: str
    request: str  # descripción legible de lo pedido (se guarda como file_name)
    # Huella de los DATOS validados (no de la respuesta): Yahoo cambia su cabecera en cada
    # llamada (precio actual, hora), y los mismos datos no deben guardarse dos veces.
    sha256: str
    freshness: str
    info: dict[str, Any] = field(default_factory=dict)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Feeds:
    def __init__(
        self,
        transport: HttpTransport | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.transport = transport or UrllibTransport()
        self.clock = clock or (lambda: datetime.now(UTC))
        self.sleep = sleep

    # --- red ------------------------------------------------------------------------------------
    def _get(self, url: str) -> tuple[int, bytes]:
        """GET con reintentos ante cortes, 429 y 5xx. Los 4xx se devuelven: cada proveedor
        explica en su cuerpo qué falla (símbolo inexistente, rango no válido…)."""
        last = ""
        for attempt in range(RETRIES):
            try:
                result = self.transport.request("GET", url, headers={}, timeout_s=TIMEOUT_S)
            except TransportError as exc:
                last = str(exc)
            else:
                if result.status < 500 and result.status != 429:
                    return result.status, result.body
                last = f"HTTP {result.status}"
            if attempt < RETRIES - 1:
                self.sleep(2.0 * (attempt + 1))
        host = urllib.parse.urlsplit(url).hostname
        raise FeedError(f"{host} no respondió tras {RETRIES} intentos ({last})")

    # --- Yahoo Finance --------------------------------------------------------------------------
    def yahoo_bars(
        self, remote: str, *, start: datetime, end: datetime, timeframe: str
    ) -> FeedResult:
        if not _YAHOO_SYMBOL.match(remote):
            raise FeedError(f"Símbolo de Yahoo no válido: {remote!r} (p. ej. SPY, ES=F, EURUSD=X)")
        if timeframe not in YAHOO_INTERVALS:
            raise FeedError(
                f"Temporalidad no disponible en Yahoo: {timeframe} ({list(YAHOO_INTERVALS)})"
            )
        start, end = _utc(start), _utc(end)
        if end <= start:
            raise FeedError("El final debe ser posterior al inicio")
        query = urllib.parse.urlencode(
            {
                "period1": int(start.timestamp()),
                "period2": int(end.timestamp()),
                "interval": YAHOO_INTERVALS[timeframe],
                "includePrePost": "false",
            }
        )
        url = f"https://{YAHOO_HOST}/v8/finance/chart/{urllib.parse.quote(remote)}?{query}"
        status, body = self._get(url)
        return self._yahoo_parse(
            body, status, remote=remote, timeframe=timeframe, start=start, end=end
        )

    def _yahoo_parse(
        self,
        body: bytes,
        status: int,
        *,
        remote: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> FeedResult:
        try:
            chart = json.loads(body.decode("utf-8"))["chart"]
        except (ValueError, KeyError, UnicodeDecodeError) as exc:
            raise FeedError(f"Respuesta de Yahoo no reconocida (HTTP {status})") from exc
        if chart.get("error") or not chart.get("result"):
            error = chart.get("error") or {}
            raise FeedError(
                f"Yahoo: {error.get('description') or error.get('code') or 'sin datos'}"
            )
        result = chart["result"][0]
        meta = result.get("meta", {})
        stamps = result.get("timestamp") or []
        quote = (result.get("indicators", {}).get("quote") or [{}])[0]
        if not stamps:
            raise FeedError("Yahoo no devolvió barras para ese rango")
        seconds = timeframe_seconds(timeframe)
        now = self.clock()
        lines = ["timestamp,open,high,low,close,volume"]
        skipped = {"barra en formación": 0, "barra vacía en la fuente": 0}
        for i, ts in enumerate(stamps):
            begin = datetime.fromtimestamp(ts, UTC)
            cells = [_cell(quote.get(k), i) for k in ("open", "high", "low", "close", "volume")]
            if timeframe != "1d" and begin + timedelta(seconds=seconds) > now:
                skipped["barra en formación"] += 1  # aún abierta: no es un dato definitivo
            elif not any(cells[:4]):
                skipped["barra vacía en la fuente"] += 1  # Yahoo publica huecos como null
            else:
                lines.append(",".join([begin.strftime("%Y-%m-%d %H:%M:%S"), *cells]))
        if len(lines) == 1:
            raise FeedError(f"Yahoo no devolvió ninguna barra cerrada con datos ({skipped})")
        bars, report = parse_bars(("\n".join(lines)).encode(), timezone="UTC", timeframe=timeframe)
        for reason, count in skipped.items():
            if count:
                report.rows_read += count
                report.rejected[reason] = count
        report.notes.extend(_yahoo_notes(meta))
        return FeedResult(
            kind="bars",
            items=bars,
            quality=report,
            source="Yahoo Finance (API de gráficos v8)",
            request=f"yahoo:{remote} {timeframe} {start:%Y-%m-%d %H:%M}→{end:%Y-%m-%d %H:%M} UTC",
            sha256=_digest(f"yahoo:{remote}:{timeframe}", bars),
            freshness="delayed",
            info={
                "remote_symbol": meta.get("symbol", remote),
                "currency": meta.get("currency"),
                "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
                "exchange_timezone": meta.get("exchangeTimezoneName"),
                "instrument_type": meta.get("instrumentType"),
            },
        )

    # --- Dukascopy ------------------------------------------------------------------------------
    def dukascopy_ticks(
        self,
        symbol: str,
        *,
        start: datetime,
        end: datetime,
        price_scale: float | None = None,
    ) -> FeedResult:
        symbol = symbol.upper()
        if not _DUKA_SYMBOL.match(symbol):
            raise FeedError(f"Símbolo de Dukascopy no válido: {symbol!r} (p. ej. EURUSD)")
        scale = price_scale or dukascopy_scale(symbol)
        hours = self._hours(start, end)
        lines = ["timestamp,price,bid,ask"]
        empty = 0
        for hour in hours:
            body = self._dukascopy_hour(symbol, hour, only=len(hours) == 1)
            records = decode_bi5(body)
            empty += not records
            lines.extend(_tick_line(hour, record, scale) for record in records)
        if len(lines) == 1:
            raise FeedError(
                f"Dukascopy no tiene ticks de {symbol} en ese rango (¿fin de semana o festivo?)"
            )
        ticks, report = parse_ticks(("\n".join(lines)).encode(), timezone="UTC")
        report.notes.append(
            "Cotizaciones bid/ask, NO operaciones: precio = punto medio y tamaño 1 por convención; "
            "el volumen de Dukascopy es liquidez ofrecida. El order flow (delta, agresión) sobre "
            "estos datos no mide operaciones reales"
        )
        report.notes.append(f"Escala de precio: 1/{scale:g} (puntos → precio)")
        if empty:
            report.notes.append(
                f"{empty} de {len(hours)} horas sin ticks (mercado cerrado o sin datos)"
            )
        return FeedResult(
            kind="ticks",
            items=ticks,
            quality=report,
            source="Dukascopy (datafeed histórico)",
            request=f"dukascopy:{symbol} {hours[0]:%Y-%m-%d %H}h→{hours[-1]:%Y-%m-%d %H}h UTC",
            sha256=_digest(f"dukascopy:{symbol}:{scale}", ticks),
            freshness="historical",
            info={"remote_symbol": symbol, "price_scale": scale, "hours": len(hours)},
        )

    def _hours(self, start: datetime, end: datetime) -> list[datetime]:
        hour, end = _utc(start).replace(minute=0, second=0, microsecond=0), _utc(end)
        hours = []
        while hour < end:
            hours.append(hour)
            hour += timedelta(hours=1)
        if not hours:
            raise FeedError("El final debe ser posterior al inicio")
        if len(hours) > MAX_DUKASCOPY_HOURS:
            raise FeedError(
                f"Máximo {MAX_DUKASCOPY_HOURS} horas por descarga (una petición por hora); "
                f"pedidas: {len(hours)}"
            )
        if hours[-1] + timedelta(hours=1) > self.clock():
            raise FeedError("Dukascopy solo sirve horas ya cerradas: elige un final anterior")
        return hours

    def _dukascopy_hour(self, symbol: str, hour: datetime, *, only: bool) -> bytes:
        """Archivo de una hora. 404 = hora sin datos; si es la única pedida, se explica."""
        url = (
            f"https://{DUKASCOPY_HOST}/datafeed/{symbol}/{hour.year}/{hour.month - 1:02d}/"
            f"{hour.day:02d}/{hour.hour:02d}h_ticks.bi5"
        )
        status, body = self._get(url)
        if status == 404:
            if only:
                raise FeedError(f"Dukascopy no tiene {symbol} a esa hora (¿símbolo o fecha?)")
            return b""
        if status != 200:
            raise FeedError(f"Dukascopy respondió HTTP {status} para {hour:%Y-%m-%d %H}h")
        return body


def _digest(prefix: str, items: list[Bar] | list[Tick]) -> str:
    digest = hashlib.sha256(prefix.encode())
    for item in items:
        digest.update(repr(item).encode())
    return digest.hexdigest()


def _tick_line(hour: datetime, record: tuple[int, int, int, float, float], scale: float) -> str:
    ms, ask, bid, _ask_volume, _bid_volume = record
    bid_p, ask_p = bid / scale, ask / scale
    ts = hour + timedelta(milliseconds=ms)
    return f"{ts:%Y-%m-%d %H:%M:%S.%f},{(bid_p + ask_p) / 2:.10g},{bid_p:.10g},{ask_p:.10g}"


def _cell(column: list[Any] | None, i: int) -> str:
    value = column[i] if column and i < len(column) else None
    return "" if value is None else repr(float(value))


def _yahoo_notes(meta: dict[str, Any]) -> list[str]:
    notes = [
        "Datos retrasados de Yahoo Finance (API no oficial; uso personal). Precios tal como los "
        "publica Yahoo (pueden estar ajustados por splits); sin ajuste por dividendos"
    ]
    if meta.get("exchangeTimezoneName"):
        notes.append(
            f"Mercado: {meta.get('fullExchangeName', '')} ({meta['exchangeTimezoneName']})"
        )
    if meta.get("instrumentType") == "CURRENCY":
        notes.append("Divisas: Yahoo no publica volumen (aparece como 0)")
    return notes


def decode_bi5(body: bytes) -> list[tuple[int, int, int, float, float]]:
    """Archivo horario de Dukascopy → registros (ms, ask, bid, vol. ask, vol. bid)."""
    if not body:
        return []  # hora sin ticks
    try:
        raw = lzma.decompress(body)
    except lzma.LZMAError as exc:
        raise FeedError("Archivo .bi5 de Dukascopy dañado (no es LZMA válido)") from exc
    if len(raw) % _RECORD.size:
        raise FeedError(f"Archivo .bi5 con tamaño inesperado ({len(raw)} bytes)")
    return [_RECORD.unpack_from(raw, i) for i in range(0, len(raw), _RECORD.size)]


def dukascopy_scale(symbol: str) -> float:
    """Divisor de precio de Dukascopy para divisas: JPY 1000 (verificado con USDJPY), resto
    100 000 (verificado con EURUSD, contrastado con Yahoo).

    Para metales, índices, materias primas u otros instrumentos hay que indicarlo
    (``price_scale``): no se adivina, porque un divisor equivocado da precios falsos.
    """
    if _FX.match(symbol) and symbol[:3] in CURRENCIES and symbol[3:] in CURRENCIES:
        return 1_000.0 if symbol.endswith("JPY") else 100_000.0
    raise FeedError(
        f"No conozco la escala de precio de {symbol} en Dukascopy: indícala (price_scale), "
        "p. ej. 1000 si el precio tiene 3 decimales"
    )
