"""Integración del Computer Engine con el Mission Engine (Bloque 10).

* Herramienta de misión ``computer.task`` (**nivel 2**: una persona autoriza que la misión actúe
  sobre el ordenador). Dentro, el Computer Engine aplica además sus propias reglas: los pasos de
  nivel 2 y 3 vuelven a pedir autorización.
* Agente ``computer`` (Computer Agent), el único que puede usar esa herramienta.
* Tipo de misión ``ordenador``: peticiones que deben ejecutarse en el equipo («crea una aplicación
  de gestión de inventario y déjala funcionando»).

La persona responsable de la tarea del ordenador es **quien creó la misión**; si la creó una IA o
un agente, el Computer Engine la rechaza (siempre tiene que responder una persona).
"""

from __future__ import annotations

import threading
from typing import Any

from pydantic import Field

from stanley.backend.db.models import Mission
from stanley.computer.engine import ComputerEngine, ComputerError
from stanley.computer.models import TaskCreate, TaskState
from stanley.missions.agents import AgentSpec, register_agent
from stanley.missions.models import MissionCreate
from stanley.missions.planner import REPORT, _Builder, register_template
from stanley.missions.tools import MissionTool, Params, ToolContext, ToolFailure, ToolOutput
from stanley.missions.tools import register_tool as register_mission_tool

_lock = threading.Lock()
_engine: ComputerEngine | None = None


def bind(engine: ComputerEngine | None) -> None:
    """Motor que usan las misiones (el de la aplicación en marcha)."""
    global _engine
    with _lock:
        _engine = engine


def bound() -> ComputerEngine | None:
    with _lock:
        return _engine


class ComputerTaskParams(Params):
    objective: str = Field(min_length=3, max_length=2000)


def _available() -> tuple[bool, str]:
    return (True, "") if bound() is not None else (False, "El Computer Engine no está activo")


def computer_task(p: ComputerTaskParams, ctx: ToolContext) -> ToolOutput:
    engine = bound()
    if engine is None:
        raise ToolFailure("El Computer Engine no está activo")
    with engine.db.transaction() as session:
        mission = session.get(Mission, ctx.mission_id)
        responsible = mission.created_by if mission is not None else ""
    try:
        task = engine.run_and_wait(
            TaskCreate(objective=p.objective, timeout_s=max(5.0, min(ctx.deadline_s, 1800))),
            actor=responsible,
            timeout=ctx.deadline_s,
        )
    except ComputerError as exc:
        raise ToolFailure(str(exc)) from exc
    result: dict[str, Any] = task["result"]
    evidence = [{"type": "computer_task", "id": task["id"], "status": task["status"]}]
    if task["status"] == TaskState.WAITING_APPROVAL:
        raise ToolFailure(
            f"La tarea del ordenador {task['id']} espera la autorización de una persona en "
            "/ordenador; cuando la des, reintenta esta tarea de la misión"
        )
    if task["status"] != TaskState.COMPLETED:
        errors = "; ".join(e["message"][:400] for e in task["errors"]) or task["status"]
        raise ToolFailure(f"La tarea del ordenador terminó en {task['status']}: {errors}")
    lines = [f"- {item}" for item in result.get("verified", [])]
    if result.get("running_url"):
        lines.append(f"- En marcha en {result['running_url']}")
    return ToolOutput(
        f"Tarea del ordenador completada: {result['steps_completed']}/{result['steps_total']} "
        "pasos verificados",
        {"task_id": task["id"], "result": result, "report": "\n".join(lines)},
        {"computer_steps_completed": result["steps_completed"], "computer_task_ok": True},
        evidence,
    )


def _computer_template(b: _Builder, spec: MissionCreate) -> str:
    t1 = b.add(
        "Ejecutar en el ordenador",
        spec.objective,
        "computer",
        "computer.task",
        params={"objective": spec.objective},
        acceptance=[{"type": "claim_true", "claim": "computer_task_ok"}],
        expected="Tarea del ordenador completada y verificada",
    )
    return b.add(
        "Informe de la tarea",
        "Consolidar lo que se hizo realmente en el ordenador",
        "research",
        REPORT,
        params={"name": "ordenador"},
        deps=[t1],
        acceptance=[{"type": "file_exists", "path": "informes/ordenador.md"}],
    )


_registered = False


def register() -> None:
    """Registra herramienta, agente y tipo de misión (idempotente)."""
    global _registered
    with _lock:
        if _registered:
            return
        _registered = True
    register_mission_tool(
        MissionTool(
            "computer.task",
            "Ejecutar una tarea en el ordenador con el Computer Engine",
            2,
            ComputerTaskParams,
            computer_task,
            _available,
        )
    )
    register_agent(
        AgentSpec(
            "computer",
            "Computer Agent",
            "Acciones reales en el ordenador: archivos, comandos, procesos y aplicaciones",
            "Usa el Computer Engine. Informa solo de lo que se verificó de verdad; nunca "
            "simules resultados. Las acciones de riesgo las autoriza una persona.",
            "programming",
            ("computer.task",),
        )
    )
    register_template(
        "ordenador",
        r"\binventario\b.*\b(funcionando|en marcha|ordenador)\b|\ben (el|mi) ordenador\b",
        _computer_template,
        "Tarea ejecutada y verificada en el ordenador, con su informe",
    )
