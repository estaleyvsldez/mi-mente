"""Market Data Engine: lectura, zonas horarias, validación y calidad."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from stanley.quant import data, providers
from stanley.quant.data import DataError, parse_bars, parse_ticks, parse_timestamp
from stanley.quant.instruments import generic, preset

NY = ZoneInfo("America/New_York")


def test_timestamp_conversion_and_dst() -> None:
    # 9:30 en Nueva York es 14:30 UTC en invierno y 13:30 UTC en verano
    assert parse_timestamp("2024-01-15 09:30:00", NY) == datetime(2024, 1, 15, 14, 30, tzinfo=UTC)
    assert parse_timestamp("2024-07-15 09:30:00", NY) == datetime(2024, 7, 15, 13, 30, tzinfo=UTC)
    # Formatos de NinjaTrader y MetaTrader
    assert parse_timestamp("20240115 093000", NY) == datetime(2024, 1, 15, 14, 30, tzinfo=UTC)
    assert parse_timestamp("2024.01.15 09:30", NY) == datetime(2024, 1, 15, 14, 30, tzinfo=UTC)
    # 2024-03-10 02:30 no existe en Nueva York (salto de hora): se rechaza, no se inventa
    with pytest.raises(ValueError, match="inexistente"):
        parse_timestamp("2024-03-10 02:30:00", NY)
    # Fecha con barras sin orden declarado y ambigua (03/04/2024) → error explícito
    with pytest.raises(ValueError, match="ambigua"):
        parse_timestamp("03/04/2024 10:00", NY)
    assert parse_timestamp("03/04/2024 10:00", NY, "dmy").month == 4


def test_parse_bars_with_header_and_quality_report() -> None:
    raw = (
        b"Date,Open,High,Low,Close,Volume\n"
        b"2024-01-15 09:30,100,101,99.5,100.5,10\n"
        b"2024-01-15 09:31,100.5,101.5,100,101,12\n"
        b"2024-01-15 09:31,100.5,101.5,100,101,12\n"  # duplicado exacto: se descarta uno
        b"2024-01-15 09:32,101,100,102,101,5\n"  # high < low: inconsistente, se rechaza
        b"2024-01-15 09:33,101,102,100.5,abc,5\n"  # número inválido
        b"2024-01-15 09:34,101,102,100.5,101.5,0\n"
    )
    bars, report = parse_bars(raw, timezone="America/New_York")
    assert [b.close for b in bars] == [100.5, 101, 101.5]
    assert bars[0].ts == datetime(2024, 1, 15, 14, 30, tzinfo=UTC)
    assert report.rows_read == 6
    assert report.accepted == 3
    assert report.duplicates_dropped == 1
    assert sum(report.rejected.values()) == 2
    assert report.timeframe == "1m"
    assert report.zero_volume == 1
    assert report.gaps["count"] >= 1  # falta la barra de 09:32 y 09:33
    assert 0 < report.as_dict()["score"] < 100


def test_conflicting_duplicates_reject_both_rows() -> None:
    raw = (
        b"time,open,high,low,close,volume\n"
        b"2024-01-15 09:30,1,2,0.5,1.5,1\n"
        b"2024-01-15 09:30,1,2,0.5,1.8,1\n"
        b"2024-01-15 09:31,1,2,0.5,1.5,1\n"
    )
    bars, report = parse_bars(raw, timezone="UTC")
    assert report.duplicate_conflicts == 1
    assert [b.ts.minute for b in bars] == [31]


def test_ninjatrader_end_label_is_shifted_to_bar_start() -> None:
    # Exportación NinjaTrader sin cabecera, separador ';' y marca de CIERRE de barra
    raw = b"20240115 093100;100;101;99;100.5;10\n20240115 093200;100.5;102;100;101;11\n"
    bars, report = parse_bars(raw, timezone="America/New_York", label="end")
    assert bars[0].ts == datetime(2024, 1, 15, 14, 30, tzinfo=UTC)
    assert report.timeframe == "1m"


def test_metatrader_headerless_seven_columns() -> None:
    raw = (
        b"2024.01.15,10:00,1.1000,1.1010,1.0990,1.1005,120\n"
        b"2024.01.15,10:01,1.1005,1.1012,1.1000,1.1010,80\n"
    )
    bars, _ = parse_bars(raw, timezone="UTC")
    assert len(bars) == 2
    assert bars[1].close == 1.1010


def test_unsorted_input_is_sorted_and_reported() -> None:
    raw = (
        b"time,open,high,low,close,volume\n"
        b"2024-01-15 09:31,1,2,0.5,1.5,1\n"
        b"2024-01-15 09:30,1,2,0.5,1.5,1\n"
    )
    bars, report = parse_bars(raw, timezone="UTC")
    assert report.unsorted
    assert bars[0].ts < bars[1].ts


def test_weekend_gap_is_not_a_data_problem() -> None:
    raw = (
        b"time,open,high,low,close,volume\n"
        b"2024-01-12 16:57,1,2,0.5,1.5,1\n"
        b"2024-01-12 16:58,1,2,0.5,1.5,1\n"
        b"2024-01-12 16:59,1,2,0.5,1.5,1\n"  # viernes
        b"2024-01-14 18:00,1,2,0.5,1.5,1\n"  # domingo (reapertura de Globex)
        b"2024-01-14 18:01,1,2,0.5,1.5,1\n"
    )
    _, report = parse_bars(raw, timezone="America/New_York")
    assert report.gaps["by_kind"] == {"fin de semana": 1}
    assert report.gaps["long"] == 0


def test_outliers_detected_by_mad() -> None:
    rows = [f"2024-01-15 10:{m:02d},100,100.5,99.5,{100 + (m % 3) * 0.25},1" for m in range(40)]
    rows[20] = "2024-01-15 10:20,100,160,99.5,150,1"
    bars, report = parse_bars(
        ("time,open,high,low,close,volume\n" + "\n".join(rows)).encode(), timezone="UTC"
    )
    assert len(bars) == 40  # no se borra: se informa
    assert report.outliers
    assert report.outliers[0]["ts"].startswith("2024-01-15T10:20")


def test_parse_ticks_and_validation() -> None:
    raw = (
        b"timestamp,price,size,bid,ask,side\n"
        b"2024-01-15 09:30:00.100,100.25,2,100,100.25,buy\n"
        b"2024-01-15 09:30:00.200,100,1,100,100.25,S\n"
        b"2024-01-15 09:30:00.300,-1,1,100,100.25,\n"
    )
    ticks, report = parse_ticks(raw, timezone="America/New_York")
    assert len(ticks) == 2
    assert report.accepted == 2
    assert ticks[0].side == "buy"
    assert ticks[1].side == "sell"
    assert ticks[0].ts.microsecond == 100_000


def test_errors_are_explicit() -> None:
    with pytest.raises(DataError):
        parse_bars(b"", timezone="UTC")
    with pytest.raises(DataError):
        parse_bars(b"a,b\n1,2\n", timezone="UTC")
    with pytest.raises(DataError):
        parse_bars(b"time,open,high,low,close\n2024-01-01,1,1,1,1\n", timezone="Marte/Olympus")
    with pytest.raises(DataError):
        parse_ticks(b"1,2,3\n", timezone="UTC")


def test_instruments_and_tick_rounding() -> None:
    es = preset("ES")
    assert es is not None
    assert es.tick_size == 0.25
    assert es.point_value == 50
    assert es.tick_value == 12.5
    assert es.round_to_tick(5000.13) == 5000.25
    assert es.round_to_tick(5000.12) == 5000.0
    assert preset("NQ").point_value == 20  # type: ignore[union-attr]
    g = generic("XYZ", "stock")
    assert g.point_value == 1
    assert g.asset_class == "stock"


def test_providers_never_claim_realtime() -> None:
    catalog = providers.catalog()
    available = [p for p in catalog if p["status"] == "available"]
    assert [p["name"] for p in available]
    assert all(p["freshness"] != "realtime" for p in available)
    assert all(p["needs"] for p in catalog if p["status"] != "available")
    assert data.sha256(b"abc").startswith("ba7816bf")
