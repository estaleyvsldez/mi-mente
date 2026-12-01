"""Interfaz para la inteligencia artificial de STANLEY CYBER (Fase 7: PENDIENTE de conectar).

Principio de diseño: **el analista solo lee datos y devuelve texto**. No recibe el servicio, el
ejecutor, las autorizaciones ni ninguna capacidad de acción. Cualquier acción que proponga tendría
que pasar por :class:`AuthorizationService` como petición de un actor ``ai`` (origen no confiable)
y, si es activa, por una confirmación humana, que un actor de IA no puede dar.

Hoy solo existe :class:`RuleBasedAnalyst` (determinista, sin IA). Un ``ModelAnalyst`` que use el
futuro Model Router implementará el mismo ``Protocol``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from stanley.cyber.analysis import correlate, posture, prioritize


@dataclass(frozen=True)
class AnalystNote:
    summary: str
    priorities: list[str]
    recommendations: list[str]
    generated_by: str


@runtime_checkable
class CyberAnalyst(Protocol):
    def explain(self, findings: Sequence[dict[str, Any]]) -> AnalystNote: ...


class RuleBasedAnalyst:
    """Explicación determinista basada en severidad, riesgo y correlaciones (no es IA)."""

    name = "reglas deterministas (sin IA)"

    def explain(self, findings: Sequence[dict[str, Any]]) -> AnalystNote:
        items = [dict(f) for f in findings]  # copia: el analista no puede modificar el original
        state = posture(items)
        ordered = prioritize([f for f in items if f["status"] == "open"])
        correlations = correlate(items)
        if not ordered:
            summary = "No hay hallazgos abiertos en el alcance analizado."
        else:
            summary = (
                f"{state['open_findings']} hallazgos abiertos; nivel de riesgo "
                f"{state['risk_level']} (puntuación máxima {state['max_risk_score']}/10)."
            )
        if correlations:
            summary += f" {len(correlations)} IP aparecen en varias fuentes."
        priorities = [f"[{f['severity']}] {f['title']} (riesgo {f['risk']})" for f in ordered[:5]]
        recommendations = list(dict.fromkeys(f["recommendation"] for f in ordered[:5]))
        return AnalystNote(summary, priorities, recommendations, self.name)
