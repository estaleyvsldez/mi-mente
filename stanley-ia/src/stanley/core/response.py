"""Response Generator: respuesta en español a partir del estado REAL de la misión."""

from __future__ import annotations

from typing import Any

from stanley.core.models import MissionStatus

HEADERS = {
    MissionStatus.PENDING: "Plan listo, pendiente de ejecutar:",
    MissionStatus.RUNNING: "En ejecución:",
    MissionStatus.COMPLETED: "Hecho.",
    MissionStatus.FAILED: "No se ha podido completar.",
    MissionStatus.CANCELLED: "Operación detenida.",
    MissionStatus.WAITING_APPROVAL: "Necesito tu aprobación para continuar.",
    MissionStatus.NEEDS_CLARIFICATION: "Necesito una aclaración.",
}


def compose(mission: dict[str, Any]) -> str:
    status = MissionStatus(mission["status"])
    lines = [HEADERS.get(status, f"Estado: {status.value}.")]
    intent = mission.get("intent") or {}
    if status is MissionStatus.NEEDS_CLARIFICATION and intent.get("clarification"):
        lines.append(intent["clarification"])
    if intent.get("unsupported"):
        lines.append(
            "Módulos no disponibles (no implementados, no se simulan): "
            + ", ".join(intent["unsupported"])
            + "."
        )
    for step in mission.get("plan", []):
        mark = {
            "COMPLETED": "✔",
            "FAILED": "✘",
            "SKIPPED": "↷",
            "CANCELLED": "■",
            "WAITING_APPROVAL": "⏸",
        }.get(step["status"], "·")
        detail = step.get("error") or (step.get("result") or {}).get("summary", "")
        lines.append(f"{mark} {step['title']}" + (f": {detail}" if detail else ""))
        if step["status"] == "WAITING_APPROVAL" and step.get("approval"):
            lines.append(f"   → {step['approval']['summary']}")
    evaluation = mission.get("evaluation")
    if evaluation:
        lines.append(evaluation["verdict"])
    for warning in mission.get("memory_warnings", []):
        lines.append(f"Aviso (memoria): {warning}")
    return "\n".join(lines)
