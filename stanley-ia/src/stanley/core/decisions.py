"""Decision Engine: decide y REGISTRA las decisiones importantes con su motivo.

Cada decisión (interpretación, plan, módulo, herramienta, modelo, aclaración, aprobación,
reintento, parada) queda en la misión con fecha, elección, razón y alternativas descartadas, para
que el usuario pueda preguntar «¿por qué hiciste esto?».
"""

from __future__ import annotations

from typing import Any

from stanley.core.models import Capability, Decision, Intent, PlanStep
from stanley.core.reasoning import ReasoningCoordinator
from stanley.kernel.ids import utc_now


class DecisionEngine:
    def __init__(self, reasoning: ReasoningCoordinator) -> None:
        self.reasoning = reasoning

    @staticmethod
    def record(
        mission: dict[str, Any],
        kind: str,
        choice: str,
        reason: str,
        alternatives: tuple[str, ...] = (),
    ) -> Decision:
        decision = Decision(utc_now().isoformat(), kind, choice, reason, alternatives)
        mission["decisions"].append(decision.to_dict())
        return decision

    def model_choice(self, mission: dict[str, Any], capability: Capability) -> str | None:
        providers = self.reasoning.available(capability)
        if not providers:
            self.record(
                mission,
                "model",
                "reglas deterministas",
                f"No hay ningún proveedor conectado con la capacidad '{capability.value}' "
                "(el Model Router no tiene modelos utilizables con ella); no se inventan modelos.",
            )
            return None
        self.record(
            mission,
            "model",
            providers[0],
            f"Proveedor con '{capability.value}' (el Model Router elige el modelo concreto)",
            tuple(providers[1:]),
        )
        return providers[0]

    def interpretation(self, mission: dict[str, Any], intent: Intent) -> None:
        kinds = ", ".join(g.kind for g in intent.goals) or "ninguno"
        self.record(
            mission,
            "interpretation",
            kinds,
            f"Fuente: {intent.source}; objetivos detectados: {len(intent.goals)}; "
            f"módulos no disponibles: {intent.unsupported or 'ninguno'}; "
            f"acciones sensibles: {intent.sensitive_actions or 'ninguna'}",
        )

    def stop_for(self, mission: dict[str, Any], intent: Intent) -> str | None:
        """Motivo para NO ejecutar nada (aclaración, sensible o no disponible), o ``None``."""
        if intent.sensitive_actions:
            reason = intent.clarification or "acción sensible"
            self.record(mission, "approval", "no ejecutar", reason)
            return "sensitive"
        if intent.clarification:
            self.record(mission, "clarification", "preguntar al usuario", intent.clarification)
            return "clarification"
        if intent.unsupported and not intent.goals:
            reason = (
                f"Módulos no disponibles: {', '.join(intent.unsupported)}. Se consultó el "
                "registro real y no hay implementación: no se simula su ejecución."
            )
            self.record(mission, "module", "no ejecutar", reason)
            return "unsupported"
        return None

    def plan(self, mission: dict[str, Any], steps: list[PlanStep]) -> None:
        summary = " → ".join(f"{s.id}:{s.tool}" for s in steps)
        self.record(
            mission,
            "plan",
            summary,
            f"{len(steps)} pasos; dependencias: "
            + ", ".join(f"{s.id}←{s.depends_on}" for s in steps if s.depends_on)
            if any(s.depends_on for s in steps)
            else f"{len(steps)} pasos independientes",
        )
        for step in steps:
            self.record(
                mission,
                "tool",
                f"{step.id}: {step.tool} ({step.module})",
                f"Herramienta registrada para «{step.title}»; criterio: {step.success_criteria}",
            )
