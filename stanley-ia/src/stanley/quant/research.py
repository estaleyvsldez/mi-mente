"""Market Research Engine: hipótesis → experimento → estadística → limitaciones → conclusión.

Ejemplo: «¿Qué sucede con el NQ después de una apertura con fuerte desplazamiento y aumento de
volumen?». La pregunta se traduce a reglas medibles:
- **Evento:** expresión sobre las barras, p. ej.
  ``hour == 9 and minute == 35 and abs(close - shift(open, 5)) > 1.5 * atr(14)
  and volume > 1.5 * sma(volume, 20)``.
- **Resultado:** rendimiento (o rango) en las ``h`` barras siguientes, medido desde el cierre de
  la barra del evento. El evento se conoce al cierre de esa barra, así que no hay look-ahead.
- **Línea base:** el resto de barras. Opcionalmente, solo las de la misma hora del día.

Los eventos que se solapan (dentro del horizonte del anterior) se descartan para no contar dos
veces el mismo movimiento.

Estadística:
- media, mediana y tasa de aciertos;
- intervalo de confianza de la media con la t de Student (el bootstrap percentil se quedaba
  corto con pocos eventos: excluía el 0 en el 22 % de los paseos aleatorios en vez del 5 %);
- test de Welch, permutación y tamaño del efecto.

Con varios horizontes se aplica la corrección de Bonferroni. La conclusión se formula **siempre
como asociación**, nunca como causa.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from stanley.quant import stats
from stanley.quant.analysis import period
from stanley.quant.data import Bar
from stanley.quant.expressions import Context


class Hypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=300)
    question: str = Field(min_length=3, max_length=2000)
    event: str = Field(min_length=1, max_length=2000)
    direction: str = Field(default="any", pattern=r"^(any|up|down)$")  # sentido esperado
    horizons: list[int] = Field(default_factory=lambda: [5, 15, 30], min_length=1, max_length=5)
    measure: str = Field(default="return", pattern=r"^(return|range)$")
    same_time_baseline: bool = True
    alpha: float = Field(default=0.05, gt=0, lt=0.5)
    seed: int = 42


def study(
    bars: list[Bar], hyp: Hypothesis, tz: str = "UTC", *, synthetic: bool = False
) -> dict[str, Any]:
    ctx = Context(bars, tz)
    flags = ctx.evaluate(hyp.event)
    raw_events = [i for i, v in enumerate(flags) if v]
    longest = max(hyp.horizons)
    events: list[int] = []
    for i in raw_events:  # sin solapes: cada evento empieza tras el horizonte del anterior
        if (not events or i - events[-1] >= longest) and i + longest < len(bars):
            events.append(i)
    event_set = set(events)
    slots = {(bars[i].ts.hour, bars[i].ts.minute) for i in events}
    results = {}
    corrected_alpha = hyp.alpha / len(hyp.horizons)
    for h in hyp.horizons:
        outcome = [_measure(bars, i, h, hyp.measure) for i in events]
        base_idx = [
            i
            for i in range(len(bars) - h)
            if i not in event_set
            and (not hyp.same_time_baseline or (bars[i].ts.hour, bars[i].ts.minute) in slots)
        ]
        baseline = [_measure(bars, i, h, hyp.measure) for i in base_idx]
        results[f"{h}_bars"] = _compare(outcome, baseline, hyp, corrected_alpha)
    limitations = _limitations(len(events), len(raw_events), hyp, synthetic)
    significant = [k for k, v in results.items() if v.get("significant")]
    return {
        "steps": {
            "1_hypothesis": {
                "title": hyp.title,
                "question": hyp.question,
                "expected_direction": hyp.direction,
            },
            "2_variables": {
                "event": hyp.event,
                "outcome": f"{hyp.measure} en {hyp.horizons} barras",
                "baseline": "misma hora del día sin evento"
                if hyp.same_time_baseline
                else "resto de barras",
            },
            "3_data": period(bars),
            "4_design": "Estudio de eventos: medición desde el cierre de la barra del evento; "
            "eventos solapados descartados; línea base sin evento",
            "5_execution": {"events_detected": len(raw_events), "events_used": len(events)},
            "6_statistics": results,
            "7_significance": {
                "alpha": hyp.alpha,
                "bonferroni_alpha": corrected_alpha,
                "significant_horizons": significant,
            },
            "8_limitations": limitations,
            "9_conclusion": _conclusion(results, significant, len(events)),
        },
        "synthetic": synthetic,
    }


def _measure(bars: list[Bar], i: int, h: int, measure: str) -> float:
    base = bars[i].close
    window = bars[i + 1 : i + h + 1]
    if measure == "range":
        return (max(b.high for b in window) - min(b.low for b in window)) / base * 1e4
    return (window[-1].close / base - 1) * 1e4


def _compare(
    outcome: list[float], baseline: list[float], hyp: Hypothesis, alpha: float
) -> dict[str, Any]:
    if len(outcome) < 2:
        return {"n": len(outcome), "note": "Menos de 2 eventos: no se puede evaluar"}
    welch = stats.welch(outcome, baseline) if len(baseline) > 1 else {"p": None}
    perm = stats.permutation_test(outcome, baseline, seed=hyp.seed) if len(baseline) > 1 else None
    hit = (
        sum(1 for v in outcome if (v > 0 if hyp.direction != "down" else v < 0))
        / len(outcome)
        * 100
    )
    p = welch.get("p")
    return {
        "n": len(outcome),
        "baseline_n": len(baseline),
        "mean_bps": stats.mean(outcome),
        "median_bps": stats.describe(outcome)["median"],
        "baseline_mean_bps": stats.mean(baseline) if baseline else None,
        "hit_rate_pct": hit if hyp.measure == "return" else None,
        "ci95_mean_bps": stats.t_ci(outcome),
        "ci_method": "t de Student (n − 1 g.l.)",
        "welch_t": welch.get("t"),
        "p_welch": p,
        "p_permutation": perm,
        "cohen_d": stats.cohen_d(outcome, baseline),
        "significant": bool(p is not None and p < alpha and (perm or 1) < alpha),
    }


def _limitations(n: int, raw: int, hyp: Hypothesis, synthetic: bool) -> list[str]:
    out = ["Asociación estadística: no demuestra que el evento cause el movimiento"]
    if n < 30:
        out.append(f"Solo {n} eventos: resultados muy inciertos")
    if raw > n:
        out.append(f"{raw - n} eventos descartados por solaparse o por falta de datos posteriores")
    if len(hyp.horizons) > 1:
        out.append("Varios horizontes evaluados: se aplica Bonferroni (más conservador)")
    out.append("El resultado depende del periodo y del régimen de mercado estudiados")
    if synthetic:
        out.append("DATOS SINTÉTICOS: el estudio no dice nada sobre ningún mercado real")
    return out


def _conclusion(results: dict[str, Any], significant: list[str], n: int) -> str:
    if n < 2:
        return "No hay eventos suficientes para concluir nada"
    if not significant:
        return (
            "No se encontró una diferencia estadísticamente significativa frente a la línea "
            "base con los datos analizados"
        )
    parts = [
        f"{k}: media {results[k]['mean_bps']:.1f} pb frente a "
        f"{results[k]['baseline_mean_bps']:.1f} pb"
        for k in significant
    ]
    return (
        "Se observa una diferencia significativa (asociación, no causalidad) en "
        + "; ".join(parts)
        + ". Conviene validarla fuera de muestra antes de usarla."
    )
