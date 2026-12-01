"""Result Evaluator: compara objetivo, plan, resultados, criterios de éxito, errores y pendientes.

Una misión NO se declara completada porque una herramienta respondiera: cada paso obligatorio tiene
que haber terminado **y** haber superado su verificación de evidencias cuando la herramienta la
define (p. ej. volver a leer de la base de datos el proyecto creado).
"""

from __future__ import annotations

from typing import Any

from stanley.core.models import PlanStep, StepStatus


def evaluate(objective: str, expected: str, steps: list[PlanStep]) -> dict[str, Any]:
    criteria = []
    for step in steps:
        verified = step.evidence.get("verified")
        met = step.status is StepStatus.COMPLETED and verified is not False
        criteria.append(
            {
                "step": step.id,
                "tool": step.tool,
                "criterion": step.success_criteria,
                "status": step.status.value,
                "verified": verified,
                "evidence": step.evidence.get("detail"),
                "met": met,
            }
        )
    required = [c for c, s in zip(criteria, steps, strict=True) if s.required]
    errors = [{"step": s.id, "error": s.error} for s in steps if s.error]
    pending = [s.id for s in steps if s.status in {StepStatus.PENDING, StepStatus.WAITING_APPROVAL}]
    success = bool(required) and all(bool(c["met"]) for c in required) and not pending
    met_count = sum(bool(c["met"]) for c in criteria)
    return {
        "objective": objective,
        "expected_result": expected,
        "steps_total": len(steps),
        "criteria_met": met_count,
        "criteria": criteria,
        "errors": errors,
        "pending": pending,
        "success": success,
        "verdict": (
            f"Objetivo cumplido: {met_count}/{len(steps)} criterios verificados con evidencias."
            if success
            else f"Objetivo NO cumplido: {met_count}/{len(steps)} criterios; "
            f"{len(errors)} errores; {len(pending)} pendientes."
        ),
    }
