"""Backtest, estrategias y walk-forward: operaciones calculadas a mano y controles de sesgo."""

from __future__ import annotations

import statistics
from datetime import UTC, datetime

import pytest

from stanley.quant import backtest as bt
from stanley.quant import synthetic as synth
from stanley.quant.expressions import Context, ExpressionError
from stanley.quant.instruments import preset
from stanley.quant.strategy import StrategySpec, instantiate
from stanley.quant.walkforward import MAX_COMBINATIONS, grid, walk_forward

from .helpers import bars_from

ES = preset("ES")
assert ES is not None

# Entrada larga cuando la barra cierra por encima de su apertura (señal al cierre de la barra i,
# ejecución en la apertura de i+1). Stop 2 puntos, objetivo 2R, comisión 1 $/lado, 1 tick de
# deslizamiento (0,25 puntos) en las órdenes a mercado. ES: 50 $ por punto.
SPEC = StrategySpec(
    name="prueba a mano",
    entry_long="close > open",
    stop={"type": "points", "value": 2},
    target={"type": "r_multiple", "value": 2},
    costs={"commission_per_side": 1, "slippage_ticks": 1},
)
FLAT = (100.0, 100.5, 99.5, 100.0)
SIGNAL = (100.0, 101.0, 99.75, 101.0)
ENTRY = (101.0, 101.5, 100.5, 101.0)


def _run(
    rows: list[tuple[float, float, float, float]], spec: StrategySpec = SPEC
) -> bt.BacktestResult:
    return bt.run(bars_from(rows), spec, ES, timeframe="1m")  # type: ignore[arg-type]


def test_target_trade_by_hand() -> None:
    # Entrada 101 + 0,25 = 101,25; stop 99,25; objetivo 101,25 + 2 × 2 = 105,25 (orden límite)
    result = _run([FLAT, SIGNAL, ENTRY, (101.0, 105.5, 100.75, 105.0)])
    (trade,) = result.trades
    assert trade.entry == 101.25
    assert trade.stop == 99.25
    assert trade.target == 105.25
    assert trade.exit == 105.25
    assert trade.exit_reason == "objetivo"
    assert trade.pnl == pytest.approx(4 * 50 - 2)  # 198
    assert trade.r_multiple == pytest.approx(198 / 100)
    assert result.metrics["net_profit"] == pytest.approx(198)
    assert result.metrics["commissions"] == 2
    assert result.metrics["slippage_cost"] == pytest.approx(0.25 * 50)


def test_stop_and_target_in_same_bar_assume_stop_first() -> None:
    result = _run([FLAT, SIGNAL, ENTRY, (101.0, 105.5, 99.0, 101.0)])
    (trade,) = result.trades
    assert trade.exit_reason == "stop"
    assert trade.exit == 99.0  # 99,25 − 1 tick
    assert trade.pnl == pytest.approx((99.0 - 101.25) * 50 - 2)  # −114,5
    assert result.ambiguous_bars == 1
    assert any("stop primero" in w for w in result.warnings)


def test_gap_through_stop_fills_at_open() -> None:
    result = _run([FLAT, SIGNAL, ENTRY, (98.0, 98.5, 97.5, 98.0)])
    (trade,) = result.trades
    assert trade.exit_reason == "stop (gap)"
    assert trade.exit == 97.75
    assert trade.pnl == pytest.approx((97.75 - 101.25) * 50 - 2)  # −177


def test_latency_delays_execution() -> None:
    spec = SPEC.model_copy(update={"costs": SPEC.costs.model_copy(update={"latency_bars": 1})})
    later = (102.0, 102.5, 101.5, 102.0)
    result = _run([FLAT, SIGNAL, ENTRY, later, (102.0, 106.5, 101.75, 106.0)], spec)
    (trade,) = result.trades
    assert trade.entry == 102.25  # apertura de la barra i+2
    assert trade.exit == 106.25


def test_short_trade_and_exit_rule() -> None:
    spec = StrategySpec(
        name="corto",
        entry_short="close < open",
        exit_short="close > open",
        stop={"type": "points", "value": 5},
        target={"type": "none"},
    )
    down = (100.0, 100.25, 99.0, 99.0)
    result = _run([FLAT, down, (99.0, 99.5, 98.0, 98.5), (98.5, 99.0, 98.0, 99.0), FLAT], spec)
    (trade,) = result.trades
    assert trade.direction == -1
    assert trade.entry == 99.0
    assert trade.exit_reason == "regla de salida"
    assert trade.exit == 100.0  # apertura siguiente a la barra que cumple la salida
    assert trade.pnl == pytest.approx(-1.0 * 50)


def test_open_position_is_closed_at_end_and_reported() -> None:
    result = _run([FLAT, SIGNAL, ENTRY, ENTRY])
    (trade,) = result.trades
    assert trade.exit_reason == "final de los datos"
    assert "final de los datos" in " ".join(result.warnings)
    assert bt.NOT_A_GUARANTEE in result.warnings


def test_risk_sizing_skips_signals_below_one_lot() -> None:
    spec = StrategySpec.model_validate(
        SPEC.model_dump() | {"sizing": {"mode": "risk", "risk_pct": 0.05}}
    )
    # Riesgo permitido 50 $ < 100 $ por contrato (2 puntos × 50): no se opera y se cuenta
    result = _run([FLAT, SIGNAL, ENTRY, (101.0, 105.5, 100.75, 105.0)], spec)
    assert result.trades == []
    assert any("sin tamaño suficiente" in w for w in result.warnings)


def test_no_edge_on_random_walk_after_costs() -> None:
    """En paseos aleatorios el resultado bruto medio no difiere de cero: sin ventaja oculta."""
    spec = StrategySpec(
        name="cruce",
        entry_long="crosses_above(ema(close, 9), ema(close, 21))",
        exit_long="crosses_below(ema(close, 9), ema(close, 21))",
        costs={"commission_per_side": 2.5, "slippage_ticks": 1},
    )
    gross = []
    for seed in range(1, 9):
        bars = synth.bars(
            seed=seed, start=datetime(2024, 1, 2, tzinfo=UTC), count=6000, price=5000, tick=0.25
        )
        m = bt.run(bars, spec, ES, timeframe="1m").metrics  # type: ignore[arg-type]
        gross.append(m["net_profit"] + m["commissions"] + m["slippage_cost"])
    mean, se = statistics.fmean(gross), statistics.stdev(gross) / len(gross) ** 0.5
    assert abs(mean) < 3 * se


def test_lookahead_check_and_train_test_split() -> None:
    bars = synth.bars(seed=5, start=datetime(2024, 1, 2, tzinfo=UTC), count=3000, price=100)
    spec = StrategySpec(
        name="rsi", entry_long="rsi(close, 14) < 30", exit_long="rsi(close, 14) > 50"
    )
    check = bt.lookahead_check(bars, spec, "UTC", "1m")
    assert check["ok"]
    assert check["mismatches"] == []
    split = bt.train_test(bars, spec, ES, timeframe="1m", train_fraction=0.7)  # type: ignore[arg-type]
    assert split["split_at"] == bars[2100].ts.isoformat()
    assert split["test"]["trades"]
    assert all(t["entry_ts"] >= split["split_at"] for t in split["test"]["trades"])
    assert all(t["entry_ts"] < split["split_at"] for t in split["train"]["trades"])
    with pytest.raises(ValueError, match="fracción"):
        bt.split_index(bars, 0.95)


def test_expression_language_is_safe_and_causal() -> None:
    bars = bars_from([FLAT, SIGNAL, ENTRY, (101.0, 105.5, 100.75, 105.0)])
    ctx = Context(bars)
    assert ctx.evaluate("shift(close, 1)") == [None, 100.0, 101.0, 101.0]
    assert ctx.evaluate("close > open") == [False, True, False, True]
    for bad in (
        "shift(close, -1)",  # futuro
        "shift(close, 0)",
        "__import__('os')",
        "close.real",
        "ema",  # función sin llamar
        "[close]",
        "open(1)",
    ):
        with pytest.raises(ExpressionError):
            ctx.evaluate(bad)


def test_strategy_templates_and_fingerprint() -> None:
    template = {
        "name": "plantilla",
        "entry_long": "close > sma(close, {n})",
        "stop": {"value": "{k}"},
    }
    spec = instantiate(template, {"n": 20, "k": 1.5})
    assert spec.entry_long == "close > sma(close, 20)"
    assert spec.stop.value == 1.5
    assert spec.fingerprint() == instantiate(template, {"n": 20, "k": 1.5}).fingerprint()
    assert spec.fingerprint() != instantiate(template, {"n": 21, "k": 1.5}).fingerprint()
    with pytest.raises(ValueError, match="Faltan"):
        instantiate(template, {"n": 20})


def test_walk_forward_flags_overfitting_on_random_data() -> None:
    bars = synth.bars(
        seed=11, start=datetime(2024, 1, 2, tzinfo=UTC), count=6000, price=5000, tick=0.25
    )
    template = {
        "name": "cruce",
        "entry_long": "crosses_above(ema(close, {f}), ema(close, {s}))",
        "exit_long": "crosses_below(ema(close, {f}), ema(close, {s}))",
        "costs": {"commission_per_side": 2.5, "slippage_ticks": 1},
    }
    result = walk_forward(
        bars,
        template,
        {"f": [5, 9], "s": [21, 34]},
        ES,
        timeframe="1m",
        train_bars=1500,
        test_bars=750,  # type: ignore[arg-type]
    )
    windows = result["windows"]
    assert len(windows) == (6000 - 1500) // 750
    for w in windows:  # cada ventana OOS empieza donde acaba su IS, sin solaparse
        assert w["out_of_sample"]["from"] > w["in_sample"]["to"]
    assert result["oos_combined"]["trades"] == sum(
        w["out_of_sample"]["metrics"]["trades"] for w in windows
    )
    assert bt.NOT_A_GUARANTEE in result["warnings"]
    assert len(grid({"a": [1, 2], "b": [1, 2, 3]})) == 6
    with pytest.raises(ValueError, match="Demasiadas"):
        grid({"a": list(range(MAX_COMBINATIONS + 1))})
