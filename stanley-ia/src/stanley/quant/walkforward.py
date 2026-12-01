"""Walk-Forward Analysis: optimizar dentro de muestra, validar fuera y medir la estabilidad.

Para cada ventana:
1. **Dentro de muestra (IS):** se prueban todas las combinaciones de la rejilla de parámetros y
   se elige la mejor según el objetivo, con un mínimo de operaciones.
2. **Fuera de muestra (OOS):** se evalúa esa combinación en el periodo siguiente, nunca visto al
   optimizar. Las barras anteriores solo sirven de calentamiento.

Los resultados IS y OOS se presentan **por separado**. La concatenación OOS es la estimación
honesta. La eficiencia (rendimiento OOS por barra / rendimiento IS por barra), la consistencia
de los parámetros elegidos y la proporción de ventanas OOS positivas ayudan a detectar la
sobreoptimización.
"""

from __future__ import annotations

import itertools
import statistics
from collections import Counter
from typing import Any

from stanley.quant.backtest import NOT_A_GUARANTEE, run
from stanley.quant.data import Bar
from stanley.quant.instruments import InstrumentSpec
from stanley.quant.strategy import instantiate

OBJECTIVES = ("net_profit", "profit_factor", "sharpe", "expectancy")
MAX_COMBINATIONS = 200


def grid(params: dict[str, list[float]]) -> list[dict[str, float]]:
    if not params:
        raise ValueError("La rejilla de parámetros está vacía")
    names = list(params)
    combos = [
        dict(zip(names, values, strict=True)) for values in itertools.product(*params.values())
    ]
    if len(combos) > MAX_COMBINATIONS:
        raise ValueError(f"Demasiadas combinaciones ({len(combos)}); máximo {MAX_COMBINATIONS}")
    return combos


def _score(metrics: dict[str, Any], objective: str, min_trades: int) -> float:
    if metrics["trades"] < min_trades:
        return float("-inf")
    value = metrics.get(objective)
    return float(value) if value is not None else float("-inf")


def walk_forward(
    bars: list[Bar],
    template: dict[str, Any],
    params: dict[str, list[float]],
    instrument: InstrumentSpec,
    *,
    timeframe: str,
    train_bars: int,
    test_bars: int,
    anchored: bool = False,
    objective: str = "net_profit",
    min_trades: int = 5,
) -> dict[str, Any]:
    if objective not in OBJECTIVES:
        raise ValueError(f"Objetivo no válido. Opciones: {OBJECTIVES}")
    if train_bars < 50 or test_bars < 10:
        raise ValueError("Ventanas demasiado cortas (entrenamiento ≥ 50 barras, prueba ≥ 10)")
    combos = grid(params)
    specs = {i: instantiate(template, c) for i, c in enumerate(combos)}
    windows = []
    start = 0
    while start + train_bars + test_bars <= len(bars):
        is_lo = 0 if anchored else start
        is_hi = start + train_bars
        windows.append(
            _window(
                bars,
                specs,
                combos,
                instrument,
                timeframe,
                (is_lo, is_hi),
                test_bars,
                objective,
                min_trades,
            )
        )
        start += test_bars
    if not windows:
        raise ValueError("No caben ventanas: amplía los datos o reduce las ventanas")
    return _summary(windows, combos, objective) | {
        "windows": windows,
        "anchored": anchored,
        "objective": objective,
        "train_bars": train_bars,
        "test_bars": test_bars,
        "combinations": len(combos),
        "warnings": [NOT_A_GUARANTEE],
    }


def _window(
    bars: list[Bar],
    specs: dict[int, Any],
    combos: list[dict[str, float]],
    instrument: InstrumentSpec,
    timeframe: str,
    is_range: tuple[int, int],
    test_bars: int,
    objective: str,
    min_trades: int,
) -> dict[str, Any]:
    is_lo, is_hi = is_range
    in_sample = bars[is_lo:is_hi]
    scored = []
    for i, spec in specs.items():
        result = run(in_sample, spec, instrument, timeframe=timeframe)
        scored.append((_score(result.metrics, objective, min_trades), i, result.metrics))
    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best_i, best_metrics = scored[0]
    oos_end = is_hi + test_bars
    # OOS: las barras IS anteriores solo calientan indicadores; se entra únicamente en el OOS
    oos = run(
        bars[is_lo:oos_end],
        specs[best_i],
        instrument,
        timeframe=timeframe,
        trade_window=(is_hi - is_lo, oos_end - is_lo - 1),
    )
    return {
        "in_sample": {
            "from": in_sample[0].ts.isoformat(),
            "to": in_sample[-1].ts.isoformat(),
            "bars": len(in_sample),
            "metrics": _brief(best_metrics),
        },
        "out_of_sample": {
            "from": bars[is_hi].ts.isoformat(),
            "to": bars[oos_end - 1].ts.isoformat(),
            "bars": test_bars,
            "metrics": _brief(oos.metrics),
            "trades": [t.as_dict() for t in oos.trades],
        },
        "chosen": combos[best_i],
        "valid_choice": best_score != float("-inf"),
    }


def _brief(m: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "net_profit",
        "trades",
        "win_rate_pct",
        "profit_factor",
        "expectancy",
        "sharpe",
        "max_drawdown",
        "return_pct",
    )
    return {k: m.get(k) for k in keys}


def _summary(
    windows: list[dict[str, Any]], combos: list[dict[str, float]], objective: str
) -> dict[str, Any]:
    is_per_bar = [w["in_sample"]["metrics"]["net_profit"] / w["in_sample"]["bars"] for w in windows]
    oos_per_bar = [
        w["out_of_sample"]["metrics"]["net_profit"] / w["out_of_sample"]["bars"] for w in windows
    ]
    oos_trades = [t for w in windows for t in w["out_of_sample"]["trades"]]
    oos_pnl = [t["pnl"] for t in oos_trades]
    choices = Counter(tuple(sorted(w["chosen"].items())) for w in windows)
    is_mean, oos_mean = statistics.fmean(is_per_bar), statistics.fmean(oos_per_bar)
    efficiency = oos_mean / is_mean if is_mean > 0 else None
    positive = sum(1 for v in oos_per_bar if v > 0)
    flags = []
    if efficiency is not None and efficiency < 0.5:
        flags.append(f"Eficiencia walk-forward {efficiency:.2f} < 0,5: posible sobreoptimización")
    if is_mean > 0 >= oos_mean:
        flags.append("Gana dentro de muestra y pierde fuera: señal típica de sobreoptimización")
    if len(choices) > max(1, len(windows) // 2):
        flags.append("Los parámetros elegidos cambian mucho entre ventanas: baja estabilidad")
    return {
        "oos_combined": {
            "trades": len(oos_trades),
            "net_profit": sum(oos_pnl),
            "win_rate_pct": (
                100 * sum(1 for p in oos_pnl if p > 0) / len(oos_pnl) if oos_pnl else None
            ),
            "expectancy": statistics.fmean(oos_pnl) if oos_pnl else None,
        },
        "is_profit_per_bar": is_mean,
        "oos_profit_per_bar": oos_mean,
        "efficiency": efficiency,
        "oos_positive_windows": f"{positive}/{len(windows)}",
        "parameter_stability": {
            "distinct_choices": len(choices),
            "most_common": dict(choices.most_common(1)[0][0]) if choices else None,
            "most_common_share": choices.most_common(1)[0][1] / len(windows) if choices else None,
        },
        "overfitting_flags": flags,
    }
