"""Diario, riesgo, alertas, ejecución simulada e investigador IA (cifras verificadas)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from stanley.memory.analyzer import assess
from stanley.quant import alerts, execution, journal, macro, researcher, risk
from stanley.quant.instruments import preset

from .helpers import T0, bars_from, closes_to_bars

ES = preset("ES")
assert ES is not None


def _row(
    i: int, minutes: int, result: float, qty: float = 1, mistakes: tuple[str, ...] = ()
) -> dict:  # type: ignore[type-arg]
    entry = journal.JournalIn(
        instrument="ES",
        ts=T0 + timedelta(minutes=minutes),
        direction="long",
        entry=5000,
        stop_loss=4995,
        quantity=qty,
        point_value=50,
        result=result,
        mistakes=list(mistakes),
    )
    return entry.model_dump() | journal.computed(entry) | {"id": f"t{i}"}


def test_journal_computes_result_risk_r_and_session() -> None:
    entry = journal.JournalIn(
        instrument="ES",
        ts=T0,
        direction="short",
        entry=5000,
        stop_loss=5004,
        exit_price=4992,
        quantity=2,
        point_value=50,
        fees=5,
    )
    row = journal.computed(entry)
    assert row["risk"] == 4 * 2 * 50
    assert row["result"] == 8 * 2 * 50 - 5
    assert row["session"] == "london,new_york_rth"  # 9:30 NY = 14:30 Londres en marzo
    assert journal.r_multiple(row) == pytest.approx(795 / 400)
    with pytest.raises(ValueError, match="zona horaria"):
        journal.JournalIn(instrument="ES", ts=datetime(2024, 1, 1), direction="long", entry=1)


def test_journal_statistics_and_behaviour_patterns() -> None:
    rows = [
        _row(1, 0, 250),
        _row(2, 60, -250, mistakes=("entrada tardía",)),
        _row(3, 70, -500, qty=2, mistakes=("entrada tardía",)),  # más tamaño 10 min tras perder
        _row(4, 200, 500),
    ]
    summary = journal.summarize(rows)
    assert summary["net"] == 0
    assert summary["win_rate_pct"] == 50
    assert summary["profit_factor"] == pytest.approx(750 / 750)
    found = {p["type"]: p for p in journal.patterns(rows)}
    assert found["error repetido"]["occurrences"] == 2
    assert found["error repetido"]["net_result"] == -750
    assert found["posible operación de revancha"]["trade_ids"] == ["t3"]
    by_hour = journal.stats_by(rows, "hour")
    assert {g["group"] for g in by_hour} == {"14:00 UTC", "15:00 UTC", "17:00 UTC"}
    with pytest.raises(ValueError, match="Dimensión"):
        journal.stats_by(rows, "color")


def test_screenshots_are_checked_by_content() -> None:
    assert journal.image_extension(b"\x89PNG\r\n\x1a\n" + b"0" * 10) == ".png"
    assert journal.image_extension(b"\xff\xd8\xff" + b"0" * 10) == ".jpg"
    with pytest.raises(ValueError, match="PNG o JPEG"):
        journal.image_extension(b"<svg onload=alert(1)>")


def test_position_size_and_order_risk_checks() -> None:
    size = risk.position_size(equity=100_000, risk_pct=1, entry=5000, stop=4990, instrument=ES)  # type: ignore[arg-type]
    assert size["quantity"] == 2  # 1000 $ / (10 puntos × 50 $) = 2
    assert size["stop_ticks"] == 40
    limits = risk.RiskLimits()
    ok = risk.check_order(
        {"side": "buy", "quantity": 1, "price": 5000, "stop_loss": 4990},
        ES,
        limits,
        open_positions=[],
        realized_today=0,  # type: ignore[arg-type]
    )
    assert ok["allowed"]
    assert ok["risk"] == 500
    blocked = risk.check_order(
        {"side": "buy", "quantity": 1, "price": 5000, "stop_loss": 5010},
        ES,
        limits,
        open_positions=[],
        realized_today=-2500,  # type: ignore[arg-type]
    )
    text = " ".join(blocked["violations"])
    assert not blocked["allowed"]
    assert "lado equivocado" in text
    assert "Pérdida diaria" in text
    no_stop = risk.check_order(
        {"side": "sell", "quantity": 1, "price": 5000},
        ES,
        limits,
        open_positions=[],
        realized_today=0,  # type: ignore[arg-type]
    )
    assert "sin stop" in " ".join(no_stop["violations"]) or "no tiene stop" in " ".join(
        no_stop["violations"]
    )
    assert risk.risk_reward(100, 98, 106) == 3


def test_simulated_fills_and_net_position_accounting() -> None:
    order = execution.OrderIn(instrument="ES", side="buy", quantity=2, reference_price=5000)
    fill = execution.SimulatedBroker(slippage_ticks=1).execute(order, 5000, ES)  # type: ignore[arg-type]
    assert fill.price == 5000.25
    assert "Simulado" in fill.note
    pos, realized = execution.apply_fill(None, "buy", 2, 5000.25, 50)
    assert pos == {"quantity": 2, "avg_price": 5000.25}
    pos, realized = execution.apply_fill(pos, "buy", 2, 5001.25, 50)
    assert pos["avg_price"] == pytest.approx(5000.75)
    pos, realized = execution.apply_fill(pos, "sell", 3, 5002.75, 50)
    assert pos["quantity"] == 1
    assert realized == pytest.approx(2 * 3 * 50)
    pos, realized = execution.apply_fill(pos, "sell", 2, 5000.75, 50)  # da la vuelta
    assert pos == {"quantity": -1, "avg_price": 5000.75}
    assert realized == 0
    assert execution.LIVE_ADAPTERS == {}
    with pytest.raises(ValueError, match="reference_price"):
        execution.OrderIn(instrument="ES", side="buy", quantity=1)


def test_alert_rules_return_evidence_or_nothing() -> None:
    bars = closes_to_bars([100.0 + i * 0.25 for i in range(30)])
    fired = alerts.evaluate("expression", {"condition": "close > sma(close, 10)"}, bars=bars)
    assert fired is not None
    assert fired["evidence"]["close"] == bars[-1].close
    assert fired["data_ts"] == bars[-1].ts.isoformat()
    assert alerts.evaluate("expression", {"condition": "close < sma(close, 10)"}, bars=bars) is None
    spike = [*bars[:-1], bars[-1].__class__(bars[-1].ts, 1, 2, 0.5, 1.5, 1000)]
    found = alerts.evaluate("volume_spike", {"multiple": 3, "lookback": 20}, bars=spike)
    assert found is not None
    assert found["evidence"]["ratio"] == pytest.approx(10)
    event = macro.MacroEvent(
        "CPI", "IPC", "US", T0 + timedelta(minutes=20), None, 3.1, 3.2, "%", 3, "BLS"
    )
    soon = alerts.evaluate("macro_event", {"minutes": 30}, events=[event], now=T0)
    assert soon is not None
    assert alerts.evaluate("macro_event", {"minutes": 10}, events=[event], now=T0) is None


def test_alert_channels_never_pretend_delivery() -> None:
    result = alerts.deliver(["internal", "telegram", "discord", "email", "sms"])
    assert result["internal"] == "entregada"
    for channel in ("telegram", "discord", "email"):
        assert result[channel].startswith("pendiente")
    assert result["sms"] == "canal desconocido"


def test_ai_numbers_are_verified_against_computed_results() -> None:
    data = {"net_profit": 1234.567, "win_rate_pct": 47.0, "profit_factor": 0.43}
    ok = researcher.verify_numbers("Neto 1234.57 con 47 % de acierto; PF 0.43, 2024-01-02", data)
    assert ok["unverified"] == []
    assert ok["checked"] == 3
    bad = researcher.verify_numbers("Sharpe 2.5 y acierto 52.0 %", data)
    assert bad["unverified"] == ["2.5", "52.0"]
    # Un porcentaje no puede "verificarse" contra una fracción distinta por redondeo laxo
    assert researcher.verify_numbers("43.9 %", {"x": 0.43})["unverified"] == ["43.9"]
    assert researcher.verify_numbers("43.0 %", {"x": 0.43})["unverified"] == []


def test_researcher_without_model_uses_deterministic_summary() -> None:
    result = {"metrics": {"trades": 3, "net_profit": 10.0, "period": {"from": "a", "to": "b"}}}
    out = researcher.QuantResearcher(None).interpret("backtest", result)
    assert out["source"] == "automático (sin modelo)"
    assert out["verification"]["unverified"] == []
    assert "acierto n/d" in out["text"]  # lo que no se calculó no se rellena con 0
    assert "drawdown máximo n/d" in out["text"]


def test_memory_ids_are_not_flagged_as_sensitive_phone_numbers() -> None:
    """Regresión del Bloque 9 detectada en QUANT: UUID y huellas parecían teléfonos."""
    text = "Backtest 3f2b1c4e-9a7d-4e21-b8c3-1234567890ab sha256=9b919f691b805ed0f29b78c03b4b306f"
    assert not assess(text).sensitive
    assert assess("Mi teléfono es 612 345 678").sensitive


def test_bars_helper_is_consistent() -> None:
    assert bars_from([(1.0, 2.0, 0.5, 1.5)])[0].high == 2.0
    assert datetime(2024, 1, 1, tzinfo=UTC) < T0
