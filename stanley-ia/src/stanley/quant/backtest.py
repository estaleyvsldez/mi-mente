"""Backtest Engine: simulación por barras, sin look-ahead y con costes.

## Ejecución

1. Las señales se evalúan con la barra ``i`` **cerrada**. La orden se ejecuta en la apertura
   de la barra ``i + 1 + latency_bars``.
2. Costes en cada ejecución: deslizamiento (ticks) y medio spread en contra, más la comisión
   por lado y contrato.
3. El stop y el objetivo se fijan en la ejecución, a partir del ATR de la barra de la señal
   (ya conocido).
   - En cada barra con posición se comprueban con el máximo y el mínimo.
   - Si los dos caben en la misma barra, se asume que salta **primero el stop** (peor caso) y
     se cuenta (``ambiguous_bars``).
   - Si la apertura salta el stop (gap), se ejecuta en la apertura.
   - El objetivo es una orden limitada: sin deslizamiento, a su precio o a uno mejor si hay gap.
4. Salida por regla (a la apertura siguiente), por tiempo o al final de los datos (marcada).
5. Una sola posición a la vez. Una señal contraria con posición abierta solo la cierra si es la
   regla de salida.

## Verificaciones

- ``lookahead_check`` vuelve a calcular las señales con los datos cortados en varios puntos.
  Si alguna cambia, hay look-ahead y se marca.
- Los resultados nunca se presentan como garantía de resultados futuros.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from itertools import pairwise
from typing import Any

from stanley.quant import indicators as ind
from stanley.quant import stats
from stanley.quant.analysis import period
from stanley.quant.data import Bar, timeframe_seconds
from stanley.quant.expressions import Context, Series
from stanley.quant.instruments import InstrumentSpec
from stanley.quant.sessions import SESSIONS, align_completed, resample
from stanley.quant.strategy import StrategySpec

NOT_A_GUARANTEE = (
    "Resultado histórico simulado: no garantiza resultados futuros ni es una recomendación"
)


@dataclass
class Trade:
    direction: int  # 1 largo, -1 corto
    signal_ts: str
    entry_ts: str
    entry: float
    quantity: float
    stop: float | None
    target: float | None
    exit_ts: str = ""
    exit: float = 0.0
    exit_reason: str = ""
    bars: int = 0
    pnl: float = 0.0
    commission: float = 0.0
    slippage_cost: float = 0.0
    risk: float | None = None
    r_multiple: float | None = None
    entry_index: int = 0
    exit_index: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if k not in ("entry_index", "exit_index")}


@dataclass
class Signals:
    entry_long: Series
    entry_short: Series
    exit_long: Series
    exit_short: Series
    allowed: list[bool]
    atr: ind.Series


@dataclass
class BacktestResult:
    trades: list[Trade]
    equity: list[float]  # capital tras cada barra (marcado a mercado)
    equity_ts: list[str]
    metrics: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    ambiguous_bars: int = 0

    def as_dict(self, *, curve_points: int = 2000) -> dict[str, Any]:
        step = max(1, len(self.equity) // curve_points)
        return {
            "metrics": self.metrics,
            "trades": [t.as_dict() for t in self.trades],
            "equity_curve": [
                {"ts": t, "equity": round(e, 2)}
                for t, e in zip(self.equity_ts[::step], self.equity[::step], strict=True)
            ],
            "warnings": self.warnings,
            "ambiguous_bars": self.ambiguous_bars,
        }


# --- señales --------------------------------------------------------------------------------------
def compute_signals(bars: list[Bar], spec: StrategySpec, tz: str, timeframe: str) -> Signals:
    ctx = Context(bars, tz)
    for htf in spec.higher_timeframes:
        _higher(ctx, bars, htf.timeframe, htf.prefix, htf.indicators, tz, timeframe)
    for name, expr in spec.indicators.items():
        ctx.define(name, expr)

    def rule(expr: str | None) -> Series:
        return ctx.evaluate(expr) if expr else [None] * len(bars)

    filters = [ctx.evaluate(f) for f in spec.filters]
    sessions = [SESSIONS[s] for s in spec.sessions]
    allowed = [
        all(bool(f[i]) for f in filters)
        and (not sessions or any(s.contains(bars[i].ts) for s in sessions))
        for i in range(len(bars))
    ]
    atr_period = spec.stop.atr_period
    return Signals(
        rule(spec.entry_long),
        rule(spec.entry_short),
        rule(spec.exit_long),
        rule(spec.exit_short),
        allowed,
        ind.atr(bars, atr_period),
    )


def _higher(
    ctx: Context,
    bars: list[Bar],
    frame: str,
    prefix: str,
    exprs: dict[str, str],
    tz: str,
    base: str,
) -> None:
    higher = resample(bars, timeframe_seconds(frame), tz=tz)
    hctx = Context(higher.bars, tz)
    for name, expr in exprs.items():
        values = hctx.define(name, expr)
        ctx.series[f"{prefix}_{name}"] = align_completed(
            bars, timeframe_seconds(base), higher, list(values)
        )


# --- simulación -----------------------------------------------------------------------------------
@dataclass
class _State:
    equity: float
    trade: Trade | None = None
    pending: tuple[int, int, int] | None = None  # (barra de ejecución, dirección, barra señal)
    exit_at: int | None = None
    exit_reason: str = ""
    ambiguous: int = 0
    skipped: int = 0  # señales sin tamaño suficiente (no se abren)


def run(
    bars: list[Bar],
    spec: StrategySpec,
    instrument: InstrumentSpec,
    *,
    timeframe: str,
    trade_window: tuple[int, int] | None = None,
    asset_class: str | None = None,
) -> BacktestResult:
    """Backtest de ``spec`` sobre ``bars``.

    ``trade_window`` = (inicio, fin) de los índices donde se permiten **entradas**. Las barras
    anteriores sirven para calentar los indicadores: son datos pasados, no look-ahead.
    """
    if len(bars) < 3:
        raise ValueError("Hacen falta al menos 3 barras")
    sig = compute_signals(bars, spec, instrument.timezone, timeframe)
    lo, hi = trade_window or (0, len(bars) - 1)
    st = _State(equity=spec.initial_capital)
    trades: list[Trade] = []
    equity: list[float] = []
    warnings: list[str] = []
    for i, bar in enumerate(bars):
        _step_open(st, bars, i, spec, instrument, sig, trades)
        if st.trade is not None:
            st.ambiguous += _check_levels(st, bar, i, spec, instrument, trades)
        if st.trade is not None:
            _maybe_exit_signal(st, sig, i, spec, len(bars))
        elif st.pending is None and lo <= i <= hi and sig.allowed[i]:
            direction = _entry_direction(sig, i)
            if direction:
                st.pending = (i + 1 + spec.costs.latency_bars, direction, i)
        mtm = _mark(st, bar, instrument)
        equity.append(st.equity + mtm)
    if st.trade is not None:
        last = bars[-1]
        _close(
            st,
            last.close,
            len(bars) - 1,
            last,
            "final de los datos",
            spec,
            instrument,
            trades,
            slip=False,
        )
        equity[-1] = st.equity
        warnings.append("La última operación se cerró al final de los datos")
    if st.skipped:
        warnings.append(f"{st.skipped} señales sin tamaño suficiente (riesgo < 1 lote)")
    result = BacktestResult(
        trades, equity, [b.ts.isoformat() for b in bars], {}, warnings, st.ambiguous
    )
    result.metrics = metrics(result, bars, spec, asset_class or instrument.asset_class)
    result.warnings += _warnings(result)
    return result


def _entry_direction(sig: Signals, i: int) -> int:
    long_, short = bool(sig.entry_long[i]), bool(sig.entry_short[i])
    if long_ and not short:
        return 1
    if short and not long_:
        return -1
    return 0


def _step_open(
    st: _State,
    bars: list[Bar],
    i: int,
    spec: StrategySpec,
    inst: InstrumentSpec,
    sig: Signals,
    trades: list[Trade],
) -> None:
    """Ejecuciones a la apertura de la barra ``i``: salidas pendientes y entradas pendientes."""
    bar = bars[i]
    if st.trade is not None and st.exit_at == i:
        _close(st, bar.open, i, bar, st.exit_reason, spec, inst, trades, slip=True)
    if st.pending is not None and st.pending[0] == i and st.trade is None:
        _, direction, signal_i = st.pending
        st.pending = None
        _open(st, bars, i, direction, signal_i, spec, inst, sig)
    elif st.pending is not None and st.pending[0] < i:
        st.pending = None


def _adverse(price: float, direction: int, spec: StrategySpec, inst: InstrumentSpec) -> float:
    """Precio de ejecución a mercado: deslizamiento y medio spread en contra."""
    cost = (spec.costs.slippage_ticks + spec.costs.spread_ticks / 2) * inst.tick_size
    return price + direction * cost


def _open(
    st: _State,
    bars: list[Bar],
    i: int,
    direction: int,
    signal_i: int,
    spec: StrategySpec,
    inst: InstrumentSpec,
    sig: Signals,
) -> None:
    bar = bars[i]
    fill = _adverse(bar.open, direction, spec, inst)
    stop_dist = _distance(spec.stop.type, spec.stop.value, fill, sig.atr[signal_i])
    if spec.stop.type != "none" and stop_dist is None:
        return  # aún no hay ATR (calentamiento): no se opera sin stop definido
    stop = fill - direction * stop_dist if stop_dist else None
    target = _target(spec, fill, direction, stop_dist, sig.atr[signal_i])
    qty = _quantity(spec, st.equity, stop_dist, inst)
    if qty <= 0:
        st.skipped += 1
        return
    trade = Trade(
        direction,
        bars[signal_i].ts.isoformat(),
        bar.ts.isoformat(),
        fill,
        qty,
        stop,
        target,
        risk=stop_dist * qty * inst.point_value if stop_dist else None,
        entry_index=i,
    )
    trade.commission = spec.costs.commission_per_side * qty
    trade.slippage_cost = abs(fill - bar.open) * qty * inst.point_value
    st.equity -= trade.commission
    st.trade = trade
    st.exit_at = None


def _distance(kind: str, value: float, price: float, atr: float | None) -> float | None:
    if kind == "none":
        return None
    if kind == "atr":
        return value * atr if atr else None
    if kind == "points":
        return value
    return price * value / 100  # percent


def _target(
    spec: StrategySpec, fill: float, direction: int, stop_dist: float | None, atr: float | None
) -> float | None:
    t = spec.target
    if t.type == "none":
        return None
    if t.type == "r_multiple":
        dist = t.value * stop_dist if stop_dist else None
    else:
        dist = _distance(t.type, t.value, fill, atr)
    return fill + direction * dist if dist else None


def _quantity(
    spec: StrategySpec, equity: float, stop_dist: float | None, inst: InstrumentSpec
) -> float:
    sizing = spec.sizing
    if sizing.mode == "fixed":
        return sizing.quantity
    if not stop_dist:
        return 0.0
    raw = equity * sizing.risk_pct / 100 / (stop_dist * inst.point_value)
    return math.floor(raw / sizing.lot_step) * sizing.lot_step


def _check_levels(
    st: _State, bar: Bar, i: int, spec: StrategySpec, inst: InstrumentSpec, trades: list[Trade]
) -> int:
    t = st.trade
    assert t is not None  # noqa: S101 - llamado solo con posición
    d = t.direction
    stop_hit = t.stop is not None and (bar.low <= t.stop if d > 0 else bar.high >= t.stop)
    target_hit = t.target is not None and (bar.high >= t.target if d > 0 else bar.low <= t.target)
    if stop_hit and t.stop is not None:
        gap = (bar.open <= t.stop) if d > 0 else (bar.open >= t.stop)
        price = bar.open if gap else t.stop
        _close(st, price, i, bar, "stop (gap)" if gap else "stop", spec, inst, trades, slip=True)
        return 1 if target_hit and not gap else 0
    if target_hit and t.target is not None:
        gap = (bar.open >= t.target) if d > 0 else (bar.open <= t.target)
        price = bar.open if gap else t.target
        _close(st, price, i, bar, "objetivo", spec, inst, trades, slip=False)
    return 0


def _maybe_exit_signal(st: _State, sig: Signals, i: int, spec: StrategySpec, n: int) -> None:
    t = st.trade
    if t is None or st.exit_at is not None:
        return
    rule = sig.exit_long if t.direction > 0 else sig.exit_short
    reason = ""
    if rule[i]:
        reason = "regla de salida"
    elif spec.time_exit_bars and i - t.entry_index + 1 >= spec.time_exit_bars:
        reason = "salida por tiempo"
    if reason and i + 1 + spec.costs.latency_bars < n:
        st.exit_at, st.exit_reason = i + 1 + spec.costs.latency_bars, reason


def _close(
    st: _State,
    price: float,
    i: int,
    bar: Bar,
    reason: str,
    spec: StrategySpec,
    inst: InstrumentSpec,
    trades: list[Trade],
    *,
    slip: bool,
) -> None:
    t = st.trade
    assert t is not None  # noqa: S101
    fill = _adverse(price, -t.direction, spec, inst) if slip else price
    commission = spec.costs.commission_per_side * t.quantity
    t.exit_ts, t.exit, t.exit_reason, t.exit_index = bar.ts.isoformat(), fill, reason, i
    t.bars = i - t.entry_index + 1
    t.commission += commission
    t.slippage_cost += abs(fill - price) * t.quantity * inst.point_value
    gross = (fill - t.entry) * t.direction * t.quantity * inst.point_value
    t.pnl = gross - t.commission
    t.r_multiple = t.pnl / t.risk if t.risk else None
    st.equity += gross - commission
    trades.append(t)
    st.trade, st.exit_at = None, None


def _mark(st: _State, bar: Bar, inst: InstrumentSpec) -> float:
    t = st.trade
    if t is None:
        return 0.0
    return (bar.close - t.entry) * t.direction * t.quantity * inst.point_value


# --- métricas -------------------------------------------------------------------------------------
def metrics(
    result: BacktestResult, bars: list[Bar], spec: StrategySpec, asset_class: str
) -> dict[str, Any]:
    trades = result.trades
    pnls = [t.pnl for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    gross_profit, gross_loss = sum(wins), sum(losses)
    daily = _daily_returns(result.equity, bars)
    ppy = 365.0 if asset_class == "crypto" else 252.0
    dd = stats.max_drawdown(result.equity)
    avg_win = statistics.fmean(wins) if wins else None
    avg_loss = statistics.fmean(losses) if losses else None
    seconds = statistics.fmean(_durations(trades, bars)) if trades else None
    r_values = [t.r_multiple for t in trades if t.r_multiple is not None]
    return {
        "net_profit": sum(pnls),
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "trades": len(trades),
        "win_rate_pct": 100 * len(wins) / len(trades) if trades else None,
        "profit_factor": gross_profit / abs(gross_loss) if gross_loss else None,
        "expectancy": statistics.fmean(pnls) if pnls else None,
        "expectancy_r": statistics.fmean(r_values) if r_values else None,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "risk_reward": avg_win / abs(avg_loss) if avg_win and avg_loss else None,
        "max_drawdown": dd["amount"],
        "max_drawdown_pct": dd["pct"],
        "sharpe": stats.sharpe(daily, ppy),
        "sortino": stats.sortino(daily, ppy),
        "ratio_basis": f"rendimientos diarios del capital ({len(daily)} días), × √{int(ppy)}",
        "ratio_days": len(daily),
        "avg_bars_in_trade": statistics.fmean(t.bars for t in trades) if trades else None,
        "avg_time_in_trade_minutes": seconds / 60 if seconds is not None else None,
        "largest_win": max(pnls) if pnls else None,
        "largest_loss": min(pnls) if pnls else None,
        "max_consecutive_losses": _max_streak(pnls),
        "long_trades": sum(1 for t in trades if t.direction > 0),
        "short_trades": sum(1 for t in trades if t.direction < 0),
        "commissions": sum(t.commission for t in trades),
        "slippage_cost": sum(t.slippage_cost for t in trades),
        "exposure_pct": 100 * sum(t.bars for t in trades) / len(bars) if bars else 0.0,
        "return_pct": 100 * sum(pnls) / spec.initial_capital,
        "initial_capital": spec.initial_capital,
        "period": period(bars),
    }


def _durations(trades: list[Trade], bars: list[Bar]) -> list[float]:
    return [
        (bars[t.exit_index].ts - bars[t.entry_index].ts).total_seconds() + (_bar_seconds(bars))
        for t in trades
    ]


def _bar_seconds(bars: list[Bar]) -> float:
    return (bars[1].ts - bars[0].ts).total_seconds() if len(bars) > 1 else 0.0


def _daily_returns(equity: list[float], bars: list[Bar]) -> list[float]:
    closes: dict[str, float] = {}
    for value, bar in zip(equity, bars, strict=True):
        closes[bar.ts.date().isoformat()] = value
    values = list(closes.values())
    return [b / a - 1 for a, b in pairwise(values) if a > 0]


def _max_streak(pnls: Sequence[float]) -> int:
    best = current = 0
    for p in pnls:
        current = current + 1 if p <= 0 else 0
        best = max(best, current)
    return best


def _warnings(result: BacktestResult) -> list[str]:
    out = [NOT_A_GUARANTEE]
    n = len(result.trades)
    if n < 30:
        out.append(f"Solo {n} operaciones: muestra pequeña, las estadísticas son poco fiables")
    days = result.metrics.get("ratio_days", 0)
    if result.trades and days < MIN_RATIO_DAYS:
        out.append(
            f"Sharpe y Sortino calculados con solo {days} rendimientos diarios: estimación muy "
            f"inestable (se recomiendan al menos {MIN_RATIO_DAYS} días)"
        )
    if result.ambiguous_bars:
        out.append(
            f"{result.ambiguous_bars} barras con stop y objetivo a la vez: se asumió el stop "
            "primero (peor caso); los datos de mayor resolución lo resolverían"
        )
    return out


MIN_RATIO_DAYS = 30


# --- validación -----------------------------------------------------------------------------------
def split_index(bars: list[Bar], fraction: float) -> int:
    if not 0.1 <= fraction <= 0.9:
        raise ValueError("La fracción de entrenamiento debe estar entre 0,1 y 0,9")
    return int(len(bars) * fraction)


def train_test(
    bars: list[Bar],
    spec: StrategySpec,
    instrument: InstrumentSpec,
    *,
    timeframe: str,
    train_fraction: float = 0.7,
) -> dict[str, Any]:
    """Misma estrategia (parámetros fijos) evaluada por separado en entrenamiento y validación.

    La validación usa las barras anteriores solo como calentamiento.
    """
    cut = split_index(bars, train_fraction)
    train = run(bars[:cut], spec, instrument, timeframe=timeframe)
    test = run(bars, spec, instrument, timeframe=timeframe, trade_window=(cut, len(bars) - 1))
    test.metrics["period"] = period(bars[cut:])
    return {"train": train.as_dict(), "test": test.as_dict(), "split_at": bars[cut].ts.isoformat()}


def lookahead_check(
    bars: list[Bar], spec: StrategySpec, tz: str, timeframe: str, cuts: int = 5
) -> dict[str, Any]:
    """Comprueba empíricamente que las señales en ``i`` no cambian al quitar el futuro."""
    full = compute_signals(bars, spec, tz, timeframe)
    mismatches = []
    for k in range(1, cuts + 1):
        cut = len(bars) * k // (cuts + 1)
        if cut < 2:
            continue
        part = compute_signals(bars[:cut], spec, tz, timeframe)
        for name in ("entry_long", "entry_short", "exit_long", "exit_short"):
            a, b = getattr(full, name)[:cut], getattr(part, name)
            diff = [
                i
                for i in range(cut)
                if (a[i] is None) != (b[i] is None) or bool(a[i]) != bool(b[i])
            ]
            if diff:
                mismatches.append(
                    {
                        "rule": name,
                        "cut": cut,
                        "first_index": diff[0],
                        "ts": bars[diff[0]].ts.isoformat(),
                    }
                )
    return {
        "ok": not mismatches,
        "cuts": cuts,
        "mismatches": mismatches[:10],
        "method": "señales recalculadas con los datos cortados en varios puntos",
    }


def bar_delta(timeframe: str) -> timedelta:
    return timedelta(seconds=timeframe_seconds(timeframe))
