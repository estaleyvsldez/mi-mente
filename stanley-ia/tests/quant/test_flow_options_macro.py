"""Order flow, opciones, macro, sesiones e investigación: observación frente a inferencia."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest

from stanley.quant import analysis, macro, options, orderflow, research, sessions
from stanley.quant import synthetic as synth
from stanley.quant.data import Tick

from .helpers import T0, bars_from, closes_to_bars


def _tick(
    sec: float, price: float, size: float, side: str | None = None, bid=None, ask=None
) -> Tick:  # type: ignore[no-untyped-def]
    return Tick(T0 + timedelta(seconds=sec), price, size, bid, ask, side)


def test_aggressor_classification_and_its_origin() -> None:
    ticks = [
        _tick(0, 100.25, 5, "buy"),  # observado
        _tick(1, 100.25, 3, bid=100.0, ask=100.25),  # regla de cotización: al ask → compra
        _tick(2, 100.0, 4, bid=100.0, ask=100.25),  # al bid → venta
        _tick(3, 99.75, 2),  # regla del tick: baja → venta
        _tick(4, 99.75, 1),  # sin cambio → hereda el último lado
    ]
    sides, origins = orderflow.classify(ticks)
    assert sides == [1, 1, -1, -1, -1]
    assert origins == {"observed": 1, "quote_rule": 2, "tick_rule": 2}
    delta = orderflow.delta_bars(ticks, 60)
    (row,) = delta["bars"]
    assert row["buy"] == 8
    assert row["sell"] == 7
    assert row["delta"] == 1
    assert delta["basis"]["label"] == "mixto"
    assert delta["basis"]["observed_pct"] == 20.0


def test_footprint_diagonal_and_stacked_imbalances() -> None:
    # Compras al ask en 100,25/100,50/100,75 frente a ventas al bid del nivel inferior (≥ 3×)
    ticks = [_tick(0, 100.0, 5, "sell"), _tick(1, 100.25, 30, "buy"), _tick(2, 100.25, 5, "sell")]
    ticks += [_tick(3, 100.5, 30, "buy"), _tick(4, 100.5, 5, "sell"), _tick(5, 100.75, 30, "buy")]
    fp = orderflow.footprint(ticks, 60, 0.25, ratio=3, min_volume=10, stacked=3)
    (bar,) = fp["bars"]
    buys = sorted(i["price"] for i in bar["imbalances"] if i["side"] == "buy")
    assert buys == [100.25, 100.5, 100.75]
    assert bar["stacked"] == [{"side": "buy", "from": 100.25, "to": 100.75, "levels": 3}]


def test_inference_is_labelled_and_level2_is_unavailable() -> None:
    ticks = synth.ticks(seed=2, start=T0, count=3000, price=100, tick=0.25)
    result = orderflow.absorption(ticks, 60, 0.25)
    assert "inferencia" in (result["warning"] + result["criterion"]).lower() or result["warning"]
    for key in ("dom", "market_depth", "iceberg"):
        assert key in orderflow.UNAVAILABLE
    assert "No se" in orderflow.UNAVAILABLE["iceberg"]
    big = orderflow.large_trades(ticks, min_size=ticks[0].size)
    assert all(t["size"] >= ticks[0].size for t in big["trades"])
    spread = orderflow.spread_stats(ticks)
    assert spread["samples"] == len(ticks)


def test_black_scholes_textbook_values_and_parity() -> None:
    # Hull: S=100, K=100, T=1, r=5 %, σ=20 % → call 10,4506; put 5,5735
    call = options.price("C", 100, 100, 1, 0.05, 0.2)
    put = options.price("P", 100, 100, 1, 0.05, 0.2)
    assert call == pytest.approx(10.4506, abs=1e-4)
    assert put == pytest.approx(5.5735, abs=1e-4)
    assert call - put == pytest.approx(100 - 100 * math.exp(-0.05))  # paridad put-call
    g = options.greeks("C", 100, 100, 1, 0.05, 0.2)
    assert g["delta"] == pytest.approx(0.63683, abs=1e-5)
    assert g["gamma"] == pytest.approx(0.01876, abs=1e-5)
    assert g["vega"] == pytest.approx(0.37524, abs=1e-5)  # por 1 punto de volatilidad
    assert g["theta"] == pytest.approx(-0.01757, abs=1e-5)  # por día
    assert g["rho"] == pytest.approx(0.53232, abs=1e-5)  # por 1 punto de tipo


def test_implied_volatility_recovers_sigma_and_refuses_impossible_prices() -> None:
    market = options.price("P", 95, 100, 0.5, 0.03, 0.31)
    assert options.implied_vol("P", market, 95, 100, 0.5, 0.03) == pytest.approx(0.31, abs=1e-6)
    assert options.implied_vol("C", 0.0001, 100, 50, 1, 0.0) is None  # por debajo del intrínseco
    history = [0.2 + 0.01 * i for i in range(21)]  # 0,20 … 0,40
    rank = options.iv_rank(history, 0.35)
    assert rank["rank"] == pytest.approx(75.0)
    assert options.iv_rank([0.2, 0.3], 0.25)["rank"] is None  # pocas observaciones: no se inventa


def test_chain_analysis_never_infers_direction() -> None:
    asof = datetime(2024, 6, 3, 15, 0, tzinfo=UTC)
    quotes = [
        {
            "right": "C",
            "strike": 100.0,
            "expiration": "2024-06-21",
            "bid": 2.0,
            "ask": 2.2,
            "volume": 5000,
            "open_interest": 1000,
            "underlying_price": 100.0,
            "ts": asof,
            "trade_size": 2000,
        },
        {
            "right": "P",
            "strike": 95.0,
            "expiration": "2024-06-21",
            "bid": 0.5,
            "ask": 0.6,
            "volume": 1000,
            "open_interest": 4000,
            "underlying_price": 100.0,
            "ts": asof,
        },
    ]
    chain = options.chain_analysis(quotes)
    assert chain["put_call_volume_ratio"] == pytest.approx(0.2)
    assert chain["interpretation"] == options.NO_DIRECTION
    (unusual,) = chain["unusual_activity"]
    assert unusual["strike"] == 100.0
    (large,) = chain["large_trades"]
    assert large["notional"] == pytest.approx(2000 * 2.1 * 100)
    assert chain["open_close_known"] == 0


def test_macro_calendar_requires_source_and_converts_timezones() -> None:
    raw = b"event,datetime,actual,forecast,previous,source\nCPI,2024-06-12 08:30,3.3,3.4,3.4,BLS\n"
    events, report = macro.parse_calendar(raw, timezone="America/New_York", default_source="")
    (event,) = events
    assert event.ts == datetime(2024, 6, 12, 12, 30, tzinfo=UTC)
    assert event.surprise == pytest.approx(-0.1)
    assert event.source == "BLS"
    assert report["accepted"] == 1
    no_source = b"event,datetime,actual\nCPI,2024-06-12 08:30,3.3\n"
    with pytest.raises(ValueError, match="fuente"):
        macro.parse_calendar(no_source, timezone="UTC", default_source="")
    now = datetime(2024, 6, 10, tzinfo=UTC)
    assert [e["code"] for e in macro.upcoming(events, now)] == ["CPI"]


def test_resample_labels_bucket_start_and_alignment_has_no_lookahead() -> None:
    bars = closes_to_bars([float(i) for i in range(1, 11)])  # 10 barras de 1 minuto
    five = sessions.resample(bars, 300)
    assert [b.ts for b in five.bars] == [T0, T0 + timedelta(minutes=5)]
    assert [b.close for b in five.bars] == [5.0, 10.0]
    assert five.counts == [5, 5]
    aligned = sessions.align_completed(bars, 60, five, [b.close for b in five.bars])
    # Hasta que no cierra la barra de 5 minutos (al final del minuto 5) no se conoce su valor
    assert aligned[:4] == [None] * 4
    assert aligned[4] == 5.0
    assert aligned[9] == 10.0


def test_daily_resample_respects_dst() -> None:
    start = datetime(2024, 3, 8, 15, 0, tzinfo=UTC)  # viernes; el domingo 10 cambia la hora
    bars = [b for b in synth.bars(seed=1, start=start, count=4 * 24, seconds=3600)]
    daily = sessions.resample(bars, 86400, tz="America/New_York")
    hours = dict(zip([b.ts.date().isoformat() for b in daily.bars], daily.counts, strict=True))
    assert 23 in hours.values()  # día de 23 horas en Nueva York


def test_sessions_are_defined_in_local_time() -> None:
    rth = sessions.SESSIONS["new_york_rth"]
    assert rth.contains(datetime(2024, 1, 15, 14, 30, tzinfo=UTC))  # 9:30 invierno
    assert rth.contains(datetime(2024, 7, 15, 13, 30, tzinfo=UTC))  # 9:30 verano
    assert not rth.contains(datetime(2024, 7, 15, 20, 0, tzinfo=UTC))  # 16:00


def test_structure_events_are_confirmed_without_lookahead() -> None:
    rows = [
        (10, 11, 9, 10),
        (10, 12, 10, 11),
        (11, 15, 11, 14),
        (14, 14.5, 12, 13),
        (13, 13.5, 11, 12),
    ]
    rows += [(12, 12.5, 10, 11), (11, 13, 10.5, 12), (12, 16, 12, 15.5), (15.5, 16, 15, 15.8)]
    bars = bars_from([tuple(map(float, r)) for r in rows])  # type: ignore[misc]
    swings = analysis.swings(bars, strength=2)
    for swing in swings:
        assert swing["confirmed_at"] > swing["ts"]
    random_bars = synth.bars(seed=4, start=T0, count=600, price=100, tick=0.01)
    confirmed = {s["ts"]: s["confirmed_at"] for s in analysis.swings(random_bars, strength=2)}
    events = analysis.structure(random_bars, strength=2)["events"]
    assert events
    for e in events:  # una ruptura solo cuenta si el pivote ya estaba confirmado
        assert e["ts"] >= confirmed[e["pivot_ts"]]


def test_random_walk_trend_is_usually_lateral() -> None:
    labels = [
        analysis.trend(synth.bars(seed=s, start=T0, count=60, price=100, tick=0.01))["label"]
        for s in range(1, 101)
    ]
    assert labels.count("lateral") >= 85  # α = 5 %: ~5 falsos positivos esperados
    drift = synth.bars(seed=3, start=T0, count=200, price=100, tick=0.01, drift=0.001)
    assert analysis.trend(drift)["label"] == "alcista"


def test_research_study_reports_limitations_and_association_only() -> None:
    bars = synth.bars(seed=21, start=T0, count=8000, price=100, tick=0.01)
    hyp = research.Hypothesis(
        title="prueba",
        question="¿Qué pasa tras velas grandes?",
        event="abs(close - open) > 2 * atr(14)",
    )
    result = research.study(bars, hyp, synthetic=True)
    steps = result["steps"]
    assert list(steps) == [
        "1_hypothesis",
        "2_variables",
        "3_data",
        "4_design",
        "5_execution",
        "6_statistics",
        "7_significance",
        "8_limitations",
        "9_conclusion",
    ]
    assert any("SINTÉTICOS" in x for x in steps["8_limitations"])
    conclusion = steps["9_conclusion"].lower()
    assert "causa" not in conclusion or "no implica causa" in conclusion
    stats15 = steps["6_statistics"]["15_bars"]
    assert stats15["n"] == steps["5_execution"]["events_used"]
    # Sin efecto real (paseo aleatorio): ningún horizonte supera Bonferroni
    assert not any(v["significant"] for v in steps["6_statistics"].values())
