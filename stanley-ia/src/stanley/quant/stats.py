"""Estadística verificable (biblioteca estándar): la base de todas las conclusiones de QUANT.

- **Distribución t de Student:** función beta incompleta regularizada (fracción continua de
  Lentz), comprobada con valores de tabla.
- **Bootstrap y permutación:** con semilla fija, y por tanto reproducibles.
- **Sharpe y Sortino:** sobre rendimientos por periodo, anualizados con ``periods_per_year``
  (se informa siempre de qué valor se usó).
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


def mean(x: Sequence[float]) -> float:
    return statistics.fmean(x) if x else float("nan")


def stdev(x: Sequence[float]) -> float:
    return statistics.stdev(x) if len(x) > 1 else 0.0


def pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    if len(x) != len(y) or len(x) < 3:
        return None
    mx, my = mean(x), mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return None
    return sxy / math.sqrt(sxx * syy)


def ranks(x: Sequence[float]) -> list[float]:
    order = sorted(range(len(x)), key=lambda i: x[i])
    out = [0.0] * len(x)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            out[order[k]] = avg
        i = j + 1
    return out


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    return pearson(ranks(x), ranks(y))


@dataclass(frozen=True)
class Regression:
    slope: float
    intercept: float
    r2: float
    stderr: float
    t: float
    p: float
    n: int


def linregress(y: Sequence[float], x: Sequence[float] | None = None) -> Regression | None:
    xs = list(x) if x is not None else [float(i) for i in range(len(y))]
    n = len(y)
    if n < 3:
        return None
    mx, my = mean(xs), mean(y)
    sxx = sum((a - mx) ** 2 for a in xs)
    if sxx == 0:
        return None
    slope = sum((a - mx) * (b - my) for a, b in zip(xs, y, strict=True)) / sxx
    intercept = my - slope * mx
    resid = [b - (intercept + slope * a) for a, b in zip(xs, y, strict=True)]
    sse = sum(r * r for r in resid)
    sst = sum((b - my) ** 2 for b in y)
    r2 = 1 - sse / sst if sst else 0.0
    stderr = math.sqrt(sse / (n - 2) / sxx) if n > 2 else 0.0
    t = slope / stderr if stderr else math.inf * (1 if slope > 0 else -1 if slope < 0 else 0)
    p = t_two_sided(t, n - 2) if math.isfinite(t) else 0.0
    return Regression(slope, intercept, r2, stderr, t, p, n)


# --- distribución t ---------------------------------------------------------------------------
def _betacf(a: float, b: float, x: float) -> float:
    tiny, eps = 1e-300, 3e-15
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c if abs(1 + aa / c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c if abs(1 + aa / c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Beta incompleta regularizada I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    ln = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    front = math.exp(ln)
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1 - front * _betacf(b, a, 1 - x) / b


def t_two_sided(t: float, df: float) -> float:
    """p-valor bilateral de una t con ``df`` grados de libertad."""
    if df <= 0:
        return float("nan")
    return betainc(df / 2, 0.5, df / (df + t * t))


def t_quantile(p_two_sided: float, df: float) -> float:
    """Valor crítico t con p bilateral dado (bisección sobre ``t_two_sided``)."""
    lo, hi = 0.0, 1e6
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_two_sided(mid, df) > p_two_sided:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def t_ci(x: Sequence[float], level: float = 0.95) -> tuple[float, float] | None:
    """Intervalo de confianza de la media con la t de Student (n − 1 grados de libertad)."""
    if len(x) < 2:
        return None
    half = t_quantile(1 - level, len(x) - 1) * stdev(x) / math.sqrt(len(x))
    return mean(x) - half, mean(x) + half


def t_test_one(x: Sequence[float], mu: float = 0.0) -> dict[str, Any]:
    n = len(x)
    if n < 2:
        return {"n": n, "t": None, "p": None}
    se = stdev(x) / math.sqrt(n)
    t = (mean(x) - mu) / se if se else math.inf
    return {"n": n, "t": t, "p": t_two_sided(t, n - 1) if math.isfinite(t) else 0.0, "df": n - 1}


def welch(x: Sequence[float], y: Sequence[float]) -> dict[str, Any]:
    nx, ny = len(x), len(y)
    if nx < 2 or ny < 2:
        return {"t": None, "p": None, "df": None}
    vx, vy = stdev(x) ** 2 / nx, stdev(y) ** 2 / ny
    if vx + vy == 0:
        return {"t": None, "p": None, "df": None}
    t = (mean(x) - mean(y)) / math.sqrt(vx + vy)
    df = (vx + vy) ** 2 / ((vx**2) / (nx - 1) + (vy**2) / (ny - 1))
    return {"t": t, "p": t_two_sided(t, df), "df": df}


def cohen_d(x: Sequence[float], y: Sequence[float]) -> float | None:
    nx, ny = len(x), len(y)
    if nx < 2 or ny < 2:
        return None
    pooled = math.sqrt(((nx - 1) * stdev(x) ** 2 + (ny - 1) * stdev(y) ** 2) / (nx + ny - 2))
    return (mean(x) - mean(y)) / pooled if pooled else None


def bootstrap_ci(
    x: Sequence[float], *, seed: int = 0, resamples: int = 2000, level: float = 0.95
) -> tuple[float, float] | None:
    """Intervalo de confianza percentil de la media (reproducible con semilla).

    Con muestras pequeñas se queda corto (cobertura real < nominal); para la media de pocos
    eventos usa ``t_ci``.
    """
    if len(x) < 2:
        return None
    rng = random.Random(seed)  # noqa: S311 - remuestreo estadístico reproducible
    n = len(x)
    means = sorted(statistics.fmean(rng.choices(x, k=n)) for _ in range(resamples))
    lo = means[int((1 - level) / 2 * resamples)]
    hi = means[min(resamples - 1, int((1 + level) / 2 * resamples))]
    return lo, hi


def permutation_test(
    x: Sequence[float], y: Sequence[float], *, seed: int = 0, permutations: int = 2000
) -> float | None:
    """p-valor bilateral de la diferencia de medias por permutación (reproducible)."""
    if len(x) < 2 or len(y) < 2:
        return None
    rng = random.Random(seed)  # noqa: S311 - prueba estadística reproducible
    observed = abs(mean(x) - mean(y))
    pooled = list(x) + list(y)
    count = 0
    for _ in range(permutations):
        rng.shuffle(pooled)
        if abs(mean(pooled[: len(x)]) - mean(pooled[len(x) :])) >= observed - 1e-15:
            count += 1
    return (count + 1) / (permutations + 1)


# --- rendimiento ------------------------------------------------------------------------------
def sharpe(returns: Sequence[float], periods_per_year: float) -> float | None:
    if len(returns) < 2:
        return None
    sd = stdev(returns)
    return mean(returns) / sd * math.sqrt(periods_per_year) if sd else None


def sortino(returns: Sequence[float], periods_per_year: float) -> float | None:
    """Desviación a la baja sobre todos los periodos (objetivo 0)."""
    if len(returns) < 2:
        return None
    downside = math.sqrt(sum(min(r, 0.0) ** 2 for r in returns) / len(returns))
    return mean(returns) / downside * math.sqrt(periods_per_year) if downside else None


def max_drawdown(equity: Sequence[float]) -> dict[str, Any]:
    """Máxima caída desde un pico (importe y %), con sus índices."""
    peak = equity[0] if equity else 0.0
    peak_i = 0
    worst = {"amount": 0.0, "pct": 0.0, "peak": 0, "trough": 0}
    for i, value in enumerate(equity):
        if value > peak:
            peak, peak_i = value, i
        dd = peak - value
        if dd > worst["amount"]:
            worst = {
                "amount": dd,
                "pct": dd / peak * 100 if peak > 0 else 0.0,
                "peak": peak_i,
                "trough": i,
            }
    return worst


def describe(x: Sequence[float]) -> dict[str, Any]:
    if not x:
        return {"n": 0}
    data = sorted(x)
    return {
        "n": len(x),
        "mean": mean(x),
        "std": stdev(x),
        "min": data[0],
        "max": data[-1],
        "median": statistics.median(data),
        "p05": data[int(0.05 * (len(data) - 1))],
        "p95": data[int(0.95 * (len(data) - 1))],
    }
