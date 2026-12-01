"""Indicadores y estadística: valores de referencia publicados o calculados a mano."""

from __future__ import annotations

import itertools
import math
import random

import pytest

from stanley.quant import indicators as ind
from stanley.quant import stats

from .helpers import bars_from, closes_to_bars


# Ejemplo clásico de RSI(14) de Wilder (tabla de StockCharts, cierres con 4 decimales)
def _floats(text: str) -> list[float]:
    return [float(x) for x in text.split()]


RSI_CLOSES = _floats(
    "44.3389 44.0902 44.1497 43.6124 44.3278 44.8264 45.0955 45.4245 45.8433 46.0826 "
    "45.8931 46.0328 45.6140 46.2820 46.2820 46.0028 46.0328 46.4116 46.2222 45.6439 "
    "46.2122 46.2521 45.7137 46.4515 45.7835 45.3548 44.0288 44.1783 44.2181 44.5672 "
    "43.4205 42.6628 43.1314"
)
RSI_PUBLISHED = _floats(
    "70.53 66.32 66.55 69.41 66.36 57.97 62.93 63.26 56.06 62.38 54.71 50.42 39.99 "
    "41.46 41.87 45.46 37.30 33.08 37.77"
)


def _rsi_reference(closes: list[float], n: int) -> list[float]:
    """Implementación independiente y literal de la definición de Wilder."""
    changes = [b - a for a, b in itertools.pairwise(closes)]
    gain = sum(max(c, 0) for c in changes[:n]) / n
    loss = sum(max(-c, 0) for c in changes[:n]) / n
    out = [100 - 100 / (1 + gain / loss)]
    for c in changes[n:]:
        gain = (gain * (n - 1) + max(c, 0)) / n
        loss = (loss * (n - 1) + max(-c, 0)) / n
        out.append(100 - 100 / (1 + gain / loss))
    return out


def test_rsi_matches_wilder_definition_and_published_table() -> None:
    values = ind.rsi(RSI_CLOSES, 14)
    assert values[:14] == [None] * 14
    computed = [v for v in values if v is not None]
    reference = _rsi_reference(RSI_CLOSES, 14)
    assert computed == pytest.approx(reference, abs=1e-9)
    # La tabla publicada redondea los cierres: diferencias de centésimas
    assert computed == pytest.approx(RSI_PUBLISHED, abs=0.03)


def test_sma_and_ema() -> None:
    values = [1.0, 2, 3, 4, 5, 6]
    assert ind.sma(values, 3) == [None, None, 2.0, 3.0, 4.0, 5.0]
    ema = ind.ema(values, 3)  # semilla SMA(3)=2, alfa 0,5
    assert ema[2] == 2.0
    assert ema[3] == pytest.approx(3.0)
    assert ema[5] == pytest.approx(5.0)
    # EMA de una serie con valores iniciales ausentes (p. ej. otro indicador)
    shifted = ind.ema([None, None, 1.0, 2.0, 3.0], 2)
    assert shifted[:3] == [None, None, None]
    assert shifted[3] == pytest.approx(1.5)


def test_macd_is_difference_of_emas() -> None:
    closes = [100 + math.sin(i / 3) * 5 + i * 0.1 for i in range(80)]
    out = ind.macd(closes, 12, 26, 9)
    fast, slow = ind.ema(closes, 12), ind.ema(closes, 26)
    assert out["macd"][40] == pytest.approx(fast[40] - slow[40])  # type: ignore[operator]
    hist = out["histogram"][60]
    assert hist == pytest.approx(out["macd"][60] - out["signal"][60])  # type: ignore[operator]


def test_true_range_and_wilder_atr_by_hand() -> None:
    rows = [(10, 11, 9, 10), (10, 12, 10, 11), (11, 11.5, 8, 9), (9, 10, 8.5, 9.5)]
    bars = bars_from(rows)
    assert ind.true_range(bars) == [2, 2, 3.5, 1.5]
    atr = ind.atr(bars, 2)
    assert atr[1] == pytest.approx(2.0)  # media de los 2 primeros TR
    assert atr[2] == pytest.approx((2.0 * 1 + 3.5) / 2)
    assert atr[3] == pytest.approx((2.75 * 1 + 1.5) / 2)


def test_bollinger_uses_population_deviation() -> None:
    values = [2.0, 4, 4, 4, 5, 5, 7, 9]  # media 5, desviación poblacional 2
    bands = ind.bollinger(values, 8, 2)
    assert bands["middle"][-1] == pytest.approx(5)
    assert bands["upper"][-1] == pytest.approx(9)
    assert bands["lower"][-1] == pytest.approx(1)


def test_vwap_and_anchored_vwap_by_hand() -> None:
    rows = [(10, 12, 8, 10), (10, 14, 10, 12), (12, 13, 11, 12)]  # típicos 10, 12, 12
    bars = bars_from(rows)
    volumes = [100.0, 300.0, 100.0]
    bars = [
        b.__class__(b.ts, b.open, b.high, b.low, b.close, v)
        for b, v in zip(bars, volumes, strict=True)
    ]
    assert ind.vwap(bars) == pytest.approx([10, (1000 + 3600) / 400, (1000 + 3600 + 1200) / 500])
    anchored = ind.anchored_vwap(bars, 1)
    assert anchored[0] is None
    assert anchored[2] == pytest.approx((3600 + 1200) / 400)


def test_volume_profile_poc_value_area_and_nodes() -> None:
    # Barras de rango cero: todo el volumen en su precio, así el perfil se conoce de antemano
    vols = {100.0: 10, 100.25: 30, 100.5: 80, 100.75: 30, 101.0: 5, 101.25: 40, 101.5: 5}
    bars = []
    for i, (price, v) in enumerate(vols.items()):
        b = bars_from([(price, price, price, price)])[0]
        bars.append(b.__class__(b.ts.replace(minute=i), price, price, price, price, float(v)))
    vp = ind.volume_profile(step=0.25, bars=bars, node_window=1)
    assert vp["poc"] == 100.5
    # VA 70 % de 200 = 140: POC 80 → +30 (100.25 o 100.75) → +30 → 140
    assert vp["val"] == 100.25
    assert vp["vah"] == 100.75
    assert vp["value_area_pct"] == pytest.approx(70.0)
    # Nodos: máximos/mínimos locales estrictos con ventana ±1
    assert vp["hvn"] == [100.5, 101.25]
    assert vp["lvn"] == [101.0]
    assert vp["method"]


def test_indicator_argument_validation() -> None:
    with pytest.raises(ValueError, match="periodo"):
        ind.sma([1.0, 2.0], 0)


def test_t_distribution_matches_table_values() -> None:
    # Valores críticos bilaterales de tabla: p = 0,05
    for t, df in ((12.706, 1), (2.571, 5), (2.228, 10), (2.042, 30), (1.984, 100)):
        assert stats.t_two_sided(t, df) == pytest.approx(0.05, abs=5e-4)
    assert stats.t_two_sided(0.0, 10) == pytest.approx(1.0)
    assert stats.t_two_sided(3.169, 10) == pytest.approx(0.01, abs=2e-4)


def test_regression_correlation_and_welch() -> None:
    reg = stats.linregress([1.0, 3, 5, 7, 9])
    assert reg is not None
    assert reg.slope == pytest.approx(2)
    assert reg.intercept == pytest.approx(1)
    assert reg.r2 == pytest.approx(1)
    assert stats.pearson([1.0, 2, 3, 4], [2.0, 4, 6, 8]) == pytest.approx(1)
    assert stats.spearman([1.0, 2, 3, 4], [1.0, 4, 9, 16]) == pytest.approx(1)
    assert stats.pearson([1.0, 1, 1], [1.0, 2, 3]) is None
    w = stats.welch([1.0, 2, 3, 4, 5], [3.0, 4, 5, 6, 7])
    assert w["t"] == pytest.approx(-2.0)
    assert w["df"] == pytest.approx(8.0)
    assert w["p"] == pytest.approx(0.0805, abs=1e-3)
    assert stats.cohen_d([1.0, 2, 3, 4, 5], [3.0, 4, 5, 6, 7]) == pytest.approx(-2 / math.sqrt(2.5))


def test_resampling_is_reproducible_and_honest() -> None:
    rng = random.Random(1)  # noqa: S311 - datos de prueba reproducibles
    a = [rng.gauss(0, 1) for _ in range(60)]
    b = [rng.gauss(0, 1) for _ in range(60)]
    assert stats.bootstrap_ci(a, seed=3) == stats.bootstrap_ci(a, seed=3)
    p_same = stats.permutation_test(a, b, seed=3)
    assert p_same is not None
    assert p_same > 0.05  # misma distribución: no significativo
    shifted = [x + 1.5 for x in b]
    p_diff = stats.permutation_test(a, shifted, seed=3)
    assert p_diff is not None
    assert p_diff < 0.01
    ci = stats.bootstrap_ci(shifted, seed=1)
    assert ci is not None
    assert ci[0] < stats.mean(shifted) < ci[1]


def test_drawdown_sharpe_sortino_by_hand() -> None:
    dd = stats.max_drawdown([100.0, 120, 90, 110, 80, 130])
    assert dd["amount"] == 40
    assert dd["pct"] == pytest.approx(40 / 120 * 100)
    assert dd["peak"] == 1
    assert dd["trough"] == 4
    rets = [0.01, -0.02, 0.03, 0.0]
    sd = stats.stdev(rets)
    assert stats.sharpe(rets, 252) == pytest.approx(0.005 / sd * math.sqrt(252))
    downside = math.sqrt(0.02**2 / 4)
    assert stats.sortino(rets, 252) == pytest.approx(0.005 / downside * math.sqrt(252))
    assert stats.sharpe([0.01], 252) is None


def test_ranks_with_ties() -> None:
    assert stats.ranks([10.0, 20, 20, 30]) == [1, 2.5, 2.5, 4]
    assert closes_to_bars([1.0, 2.0])[1].close == 2.0


def test_t_interval_has_nominal_coverage_where_bootstrap_falls_short() -> None:
    rng = random.Random(7)  # noqa: S311 - simulación reproducible
    samples = [[rng.gauss(0, 1) for _ in range(10)] for _ in range(2000)]
    t_miss = sum(1 for x in samples if not (ci := stats.t_ci(x)) or not ci[0] < 0 < ci[1])
    assert 0.035 < t_miss / 2000 < 0.065
    assert stats.t_quantile(0.05, 10) == pytest.approx(2.228, abs=1e-3)
    boot_miss = 0
    for i, x in enumerate(samples[:300]):
        ci = stats.bootstrap_ci(x, seed=i, resamples=500)
        boot_miss += bool(ci and not ci[0] < 0 < ci[1])
    assert boot_miss / 300 > t_miss / 2000  # el percentil se queda corto con n pequeño
