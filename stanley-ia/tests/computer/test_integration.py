"""Bloque 11 — prueba 9 (integración con el Mission Engine) y prueba 10 (compatibilidad con
CORE y los bloques anteriores), con los motores reales conectados."""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import pytest

from stanley.computer import ComputerEngine
from stanley.computer import integration as computer_integration
from stanley.contracts import ModuleRegistry
from stanley.core import CoreEngine
from stanley.memory import MemoryEngine
from stanley.missions import MissionEngine
from stanley.missions.models import MissionCreate
from stanley.router import ModelRouter
from tests.computer.conftest import Env


@pytest.fixture
def stack(env: Env) -> Iterator[dict[str, Any]]:
    router = ModelRouter(env.settings.home / "router", audit=env.audit, environ={})
    memory = MemoryEngine(env.db, audit=env.audit)
    computer = env.engine(extra_roots=[])
    missions = MissionEngine(env.db, env.settings, audit=env.audit, router=router, memory=memory)
    missions.boot()
    registry = ModuleRegistry()
    registry.register("computer", computer)
    registry.register("mission_engine", missions)
    registry.register("memory", memory)
    core = CoreEngine.open(env.settings, registry, audit=env.audit)
    yield {"computer": computer, "missions": missions, "core": core, "registry": registry}
    core.close()
    missions.close()
    computer.close()
    router.close()


def _wait_status(missions: MissionEngine, mission_id: str, wanted: set[str]) -> dict[str, Any]:
    deadline = time.monotonic() + 120
    while True:
        mission = missions.get(mission_id)
        if mission["status"] in wanted:
            return mission
        assert time.monotonic() < deadline, mission["status"]
        time.sleep(0.1)


def test_9_mission_engine_runs_a_computer_task(stack: dict[str, Any]) -> None:
    missions: MissionEngine = stack["missions"]
    computer: ComputerEngine = stack["computer"]
    assert computer_integration.bound() is computer
    mission = missions.create(
        MissionCreate(
            objective="Crea una aplicación de gestión de inventario y déjala funcionando en el "
            "ordenador"
        ),
        actor="ana",
    )
    assert mission["template"] == "ordenador"
    tasks = {t["key"]: t for t in mission["tasks"]}
    assert tasks["t1"]["action"] == "computer.task"
    assert tasks["t1"]["agent_id"] == "computer"
    # nivel 2: una persona autoriza que la misión actúe sobre el ordenador
    mission = _wait_status(missions, mission["id"], {"WAITING_APPROVAL"})
    approval = next(a for a in missions.pending_approvals() if a["mission_id"] == mission["id"])
    assert approval["action"] == "computer.task"
    missions.decide(approval["id"], actor="ana", approve=True)
    mission = _wait_status(missions, mission["id"], {"COMPLETED", "PARTIAL", "FAILED"})
    assert mission["status"] == "COMPLETED", mission
    computer_tasks = computer.list_tasks()
    assert computer_tasks[0]["status"] == "completed"
    assert computer_tasks[0]["requested_by"] == "ana"  # responde quien creó la misión
    process_id = computer.get(computer_tasks[0]["id"])["result"]["process_id"]
    assert computer.processes.get(process_id)["status"] == "running"
    report = missions.report(mission["id"])
    assert "127.0.0.1" in report or "verificad" in report


def test_9b_ai_cannot_authorize_the_computer_step(stack: dict[str, Any]) -> None:
    missions: MissionEngine = stack["missions"]
    mission = missions.create(
        MissionCreate(objective='En el ordenador crea la carpeta "ia"'), actor="ana"
    )
    mission = _wait_status(missions, mission["id"], {"WAITING_APPROVAL"})
    approval = next(a for a in missions.pending_approvals() if a["mission_id"] == mission["id"])
    with pytest.raises(PermissionError):
        missions.decide(approval["id"], actor="ai", approve=True)


def test_9c_mission_created_by_an_ai_has_no_responsible_person(stack: dict[str, Any]) -> None:
    missions: MissionEngine = stack["missions"]
    computer: ComputerEngine = stack["computer"]
    mission = missions.create(
        MissionCreate(objective='En el ordenador crea la carpeta "de-la-ia"'), actor="ai"
    )
    mission = _wait_status(missions, mission["id"], {"WAITING_APPROVAL"})
    approval = next(a for a in missions.pending_approvals() if a["mission_id"] == mission["id"])
    missions.decide(approval["id"], actor="ana", approve=True)  # aunque una persona lo autorice…
    mission = _wait_status(missions, mission["id"], {"COMPLETED", "PARTIAL", "FAILED"})
    assert mission["status"] != "COMPLETED"
    task = next(t for t in mission["tasks"] if t["key"] == "t1")
    assert "persona responsable" in (task.get("error") or "")  # …la tarea exige un responsable
    assert computer.list_tasks() == []
    assert not (computer.workspace / "de-la-ia").exists()


def test_10_core_starts_a_computer_task(stack: dict[str, Any]) -> None:
    core: CoreEngine = stack["core"]
    computer: ComputerEngine = stack["computer"]
    status = {m["name"]: m["status"] for m in core.modules.status()}
    assert status["computer"] == "available"
    result = core.handle_message("c1", 'En el ordenador: crea la carpeta "desde-core"')
    text = str(result)
    assert "ordenador" in text.lower()
    tasks = computer.list_tasks()
    assert tasks
    done = computer.wait(tasks[0]["id"], 30)
    assert done["status"] == "completed"
    assert (computer.workspace / "desde-core").is_dir()


def test_10b_core_does_not_route_destructive_requests_to_the_computer(
    stack: dict[str, Any],
) -> None:
    core: CoreEngine = stack["core"]
    computer: ComputerEngine = stack["computer"]
    (computer.workspace / "no-borrar.txt").write_text("x", encoding="utf-8")
    core.handle_message("c2", 'Borra el archivo "no-borrar.txt"')
    assert computer.list_tasks() == []
    assert (computer.workspace / "no-borrar.txt").exists()
