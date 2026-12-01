"""AI Trading Researcher: interpretación de resultados con modelos del MODEL ROUTER.

- Los **cálculos ya están hechos** con código verificable: el modelo solo interpreta y explica.
- **Comprobación de cifras:** cada número del texto del modelo se busca entre los datos
  calculados (con tolerancia de redondeo). Los que no aparecen se listan como **no
  verificados** y el informe lo advierte.
- Sin modelos conectados no hay interpretación por IA. Se genera un **resumen automático
  determinista** a partir de las cifras, marcado como tal.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from stanley.router import ModelRouter
from stanley.router.engine import RouteRequest

SYSTEM = (
    "Eres un investigador cuantitativo. Interpreta SOLO los resultados que te doy (JSON). No "
    "inventes cifras: cualquier número que escribas debe estar en los datos. Distingue "
    "correlación de causalidad, señala las limitaciones y no des recomendaciones de inversión."
)
_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)?(?![\w])")
_DATES = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[+-]\d{2}:\d{2}|Z)?)?"
)


def numbers_in(value: Any) -> list[float]:
    out: list[float] = []
    if isinstance(value, bool):
        return out
    if isinstance(value, int | float):
        if math.isfinite(value):
            out.append(float(value))
    elif isinstance(value, dict):
        for v in value.values():
            out += numbers_in(v)
    elif isinstance(value, list | tuple):
        for v in value:
            out += numbers_in(v)
    return out


def verify_numbers(text: str, data: Any) -> dict[str, Any]:
    """Números del texto que no aparecen en los datos (tolerancia: redondeo a lo escrito)."""
    known = numbers_in(data)
    unverified, checked = [], 0
    for match in _NUMBER.finditer(_DATES.sub(" ", text)):  # las fechas no son cifras
        raw = match.group(0).replace(",", ".")
        value = float(raw)
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        tol = 0.5 * 10**-decimals + 1e-9
        checked += 1
        # 12 % frente a 0,12: la tolerancia del redondeo escala con la conversión
        candidates = ((value, tol), (value / 100, tol / 100), (value * 100, tol * 100))
        if not any(abs(k - c) <= t for k in known for c, t in candidates):
            unverified.append(match.group(0))
    return {"checked": checked, "unverified": sorted(set(unverified))}


def _num(value: Any, digits: int = 2) -> str:
    """Cifra calculada o «n/d»: un dato que falta nunca se convierte en 0."""
    return "n/d" if value is None else f"{value:.{digits}f}"


def deterministic_summary(kind: str, result: dict[str, Any]) -> str:
    """Resumen sin IA, construido solo con las cifras calculadas."""
    m = result.get("metrics") or {}
    if kind in ("backtest", "train_test") and m:
        return (
            f"{m.get('trades')} operaciones entre {m.get('period', {}).get('from')} y "
            f"{m.get('period', {}).get('to')}: beneficio neto {_num(m.get('net_profit'))}, "
            f"tasa de acierto {_num(m.get('win_rate_pct'), 1)} %, profit factor "
            f"{_num(m.get('profit_factor'))}, "
            f"drawdown máximo {_num(m.get('max_drawdown'))}. "
            "Resultado histórico simulado; no garantiza resultados futuros."
        )
    if kind == "walkforward":
        oos = result.get("oos_combined", {})
        return (
            f"Fuera de muestra: {oos.get('trades')} operaciones, neto "
            f"{_num(oos.get('net_profit'))}; "
            f"ventanas positivas {result.get('oos_positive_windows')}. "
            + (
                "; ".join(result.get("overfitting_flags", []))
                or "Sin señales claras de sobreoptimización."
            )
        )
    if kind == "study":
        return str(result.get("steps", {}).get("9_conclusion", "Sin conclusión"))
    return "Resumen automático no disponible para este tipo de resultado"


class QuantResearcher:
    def __init__(self, router: ModelRouter | None) -> None:
        self.router = router

    def available(self) -> bool:
        if self.router is None:
            return False
        caps = self.router.capabilities()
        return bool(self.router.available_models()) and bool({"trading", "analysis"} & caps)

    def interpret(self, kind: str, result: dict[str, Any], question: str = "") -> dict[str, Any]:
        summary = deterministic_summary(kind, result)
        if not self.available():
            return {
                "source": "automático (sin modelo)",
                "text": summary,
                "note": "No hay ningún modelo conectado en el Model Router",
                "verification": verify_numbers(summary, result),
            }
        assert self.router is not None  # noqa: S101
        payload = json.dumps(_compact(result), ensure_ascii=False, default=str)[:60_000]
        task = "trading" if "trading" in self.router.capabilities() else "analysis"
        answer = self.router.route(
            RouteRequest(
                task_type=task,
                prompt=f"Pregunta: {question or 'Interpreta los resultados'}\n\nDatos:\n{payload}",
                system=SYSTEM,
                actor="core:quant",
                origin="quant",
                allow_fallback=True,
            )
        )
        if answer.get("status") != "completed" or not answer.get("result"):
            return {
                "source": "automático (el modelo no respondió)",
                "text": summary,
                "verification": verify_numbers(summary, result),
            }
        text = str(answer["result"])
        check = verify_numbers(text, result)
        return {
            "source": f"modelo {answer.get('model')}",
            "text": text,
            "verification": check,
            "warning": (
                f"Cifras no encontradas en los datos: {', '.join(check['unverified'])}"
                if check["unverified"]
                else ""
            ),
            "baseline_summary": summary,
        }


def _compact(result: dict[str, Any]) -> dict[str, Any]:
    out = dict(result)
    for key in ("trades", "equity_curve", "rows", "windows"):
        if isinstance(out.get(key), list) and len(out[key]) > 50:
            out[key] = out[key][:50]
    return out
