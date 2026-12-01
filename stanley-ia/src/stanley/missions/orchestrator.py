"""Orchestrator: agentes adecuados, asignación, autorizaciones explicadas y consolidación.

* **Selección:** el agente que propone el plan, si está habilitado y autorizado para la acción;
  si no, otro agente habilitado que sí lo esté (se explica el cambio); si no hay ninguno, la
  tarea queda bloqueada. Solo intervienen los agentes que el plan necesita: la revisión
  independiente se añade cuando la misión no es sencilla (o si se pide).
* **Autorizaciones:** antes de pedir permiso explica qué se va a hacer, sobre qué, por qué y con
  qué riesgos. Nivel 3 exige además escribir ``CONFIRMO <acción>``.
* **Consolidación:** resultado final con el estado de cada tarea, las contradicciones, el
  veredicto de la revisión y un informe en el espacio de la misión.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from stanley.missions.agents import AGENTS, AgentSpec
from stanley.missions.models import LEVEL_LABELS
from stanley.missions.tools import TOOLS

RISK_TEXT = {
    "files.modify": "sobrescribe un archivo existente del espacio de la misión (se guarda su "
    "hash anterior)",
    "tests.run": "ejecuta el código del proyecto con pytest en tu equipo (sin aislamiento de "
    "red; con tiempo límite y entorno mínimo)",
    "scripts.run": "ejecuta un script de Python del espacio de la misión en tu equipo",
    "files.delete": "elimina un archivo del espacio de la misión de forma irreversible",
}


def choose_agent(task: dict[str, Any], enabled: dict[str, AgentSpec]) -> tuple[str | None, str]:
    """(agente, motivo). Respeta el plan; si su agente no puede, busca otro autorizado."""
    planned = task["agent_id"]
    action = task["action"]
    spec = enabled.get(planned or "")
    special = action in {"model.complete", "report.compose", "review.verify", "external.blocked"}
    if spec and (special or spec.can_use(action)):
        tool = "modelo vía Model Router" if action == "model.complete" else action
        return planned, f"{spec.name}: {spec.specialty.lower()}; usa {tool}"
    for other in enabled.values():
        if not special and other.can_use(action):
            return other.id, (
                f"{planned} no disponible o sin permiso; {other.name} sí está "
                f"autorizado a usar {action}"
            )
    return None, f"Ningún agente habilitado puede hacer «{action}»"


def binding(mission_id: str, task_key: str, action: str, params: dict[str, Any]) -> str:
    raw = json.dumps([mission_id, task_key, action, params], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def explanation(task: dict[str, Any], mission: dict[str, Any]) -> str:
    tool = TOOLS.get(task["action"])
    agent = AGENTS.get(task["agent_id"] or "")
    target = task["params"].get("path") or "el espacio de trabajo de la misión"
    lines = [
        f"Qué: {agent.name if agent else task['agent_id']} quiere usar «{task['action']}» "
        f"({tool.description.lower() if tool else 'acción'}) sobre {target}.",
        f"Para qué: tarea {task['key']} «{task['title']}» de la misión «{mission['name']}».",
        f"Riesgo: {RISK_TEXT.get(task['action'], 'puede afectar a archivos o proyectos')}.",
        f"Nivel: {LEVEL_LABELS[task['level']]}. Sin tu respuesta no se hace nada: el silencio "
        "no es consentimiento.",
    ]
    if task["level"] >= 3:
        lines.append(f"Para autorizarlo escribe exactamente: CONFIRMO {task['action']}")
    return "\n".join(lines)


def consolidate(mission: dict[str, Any], tasks: dict[str, dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for task in tasks.values():
        counts[task["status"]] = counts.get(task["status"], 0) + 1
    review = next((t for t in tasks.values() if t["action"] == "review.verify"), None)
    verdict = (
        review["result"].get("data", {}) if review and review["status"] == "COMPLETED" else None
    )
    lines = [
        f"Misión «{mission['name']}»: "
        + ", ".join(f"{v} {k.lower()}" for k, v in sorted(counts.items()))
    ]
    for task in tasks.values():
        detail = task["output"] or task["error"] or task["blocked_reason"]
        lines.append(
            f"- {task['key']} {task['title']} [{task['agent_id']}] {task['status']}: "
            f"{detail.splitlines()[0][:200] if detail else ''}"
        )
    if verdict:
        lines.append(f"Revisión independiente: {verdict['verdict']}")
        lines += [f"  · {issue}" for issue in verdict["issues"][:10]]
    blocked_model = [
        t["key"]
        for t in tasks.values()
        if t["status"] == "BLOCKED" and "Model Router" in t["blocked_reason"]
    ]
    if blocked_model:
        lines.append(
            f"Sin modelo de IA disponible: {', '.join(blocked_model)} no se ejecutaron "
            "(no se simulan)."
        )
    return {
        "text": "\n".join(lines),
        "counts": counts,
        "review": verdict,
        "blocked_without_model": blocked_model,
    }
