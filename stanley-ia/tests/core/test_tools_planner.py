from __future__ import annotations

import time

import pytest

from stanley.core.intent import IntentAnalyzer
from stanley.core.models import PlanStep, StepStatus
from stanley.core.planner import PlanError, TaskPlanner, order, slugify
from stanley.core.reasoning import ReasoningCoordinator
from stanley.core.tools import (
    NoParams,
    ToolContext,
    ToolError,
    ToolManager,
    ToolParams,
    ToolResult,
    ToolSpec,
    ToolTimeout,
)
from stanley.kernel import Level, Outcome, PermissionPolicy


class EchoParams(ToolParams):
    text: str
    times: int = 1


def _spec(tool_id: str = "test.echo", level: Level = Level.N0, timeout: float = 5, run=None, **kw):  # type: ignore[no-untyped-def]
    return ToolSpec(
        tool_id,
        "Eco",
        "Herramienta de prueba",
        EchoParams,
        "texto",
        level,
        "low",
        timeout,
        "core",
        run or (lambda p, c: ToolResult(p.text * p.times, "ok")),
        **kw,
    )


@pytest.fixture
def manager() -> ToolManager:
    return ToolManager(PermissionPolicy.with_defaults())


CTX = ToolContext("m", "s1", "user")


def test_registration_rules(manager: ToolManager) -> None:
    manager.register(_spec())
    for bad in (
        _spec("Mal Id"),
        _spec(),
        _spec("test.prohibida", Level.FORBIDDEN),
        _spec("test.lenta", timeout=500),
    ):
        with pytest.raises(ToolError):
            manager.register(bad)
    described = manager.describe()[0]
    assert described["parameters"] == ["text", "times"]
    assert described["input_schema"]["required"] == ["text"]
    assert described["permission"] == "N0"
    assert described["available"] is True


def test_parameter_validation(manager: ToolManager) -> None:
    manager.register(_spec())
    assert manager.validate("test.echo", {"text": "a", "times": 2}).times == 2  # type: ignore[attr-defined]
    with pytest.raises(ToolError, match="times"):
        manager.validate("test.echo", {"text": "a", "times": "muchas"})
    with pytest.raises(ToolError, match="Extra inputs"):
        manager.validate("test.echo", {"text": "a", "comando": "rm -rf /"})
    with pytest.raises(ToolError, match="no registrada"):
        manager.validate("shell.exec", {})


def test_permissions_and_single_use_human_approval(manager: ToolManager) -> None:
    manager.register(_spec("test.sensible", Level.N2))
    assert manager.authorize("test.sensible", "user", "b1").outcome is Outcome.NEEDS_APPROVAL
    with pytest.raises(ToolError, match="persona"):
        manager.grant("test.sensible", "ai", "b1")
    manager.grant("test.sensible", "Stanley", "b1")
    assert manager.authorize("test.sensible", "ai", "b2").outcome is Outcome.NEEDS_APPROVAL
    assert manager.authorize("test.sensible", "ai", "b1").allowed  # objetivo exacto
    assert not manager.authorize("test.sensible", "ai", "b1").allowed  # un solo uso


def test_timeout_and_availability(manager: ToolManager) -> None:
    manager.register(
        _spec("test.lenta", timeout=0.2, run=lambda p, c: (time.sleep(1), ToolResult("x", "x"))[1])
    )
    with pytest.raises(ToolTimeout):
        manager.invoke("test.lenta", manager.validate("test.lenta", {"text": "a"}), CTX)
    manager.register(_spec("test.off", available=lambda: (False, "apagada")))
    with pytest.raises(ToolError, match="apagada"):
        manager.invoke("test.off", manager.validate("test.off", {"text": "a"}), CTX)
    manager.shutdown()


def _plan(text: str) -> list[PlanStep]:
    intent = IntentAnalyzer(ReasoningCoordinator(), lambda m: True).analyze(text)
    return TaskPlanner().plan(intent)


def test_plan_links_dependencies_between_goals() -> None:
    steps = _plan('Crea un proyecto llamado "Gamma" y añade la tarea "T1" al proyecto "Gamma"')
    assert [(s.id, s.tool, s.depends_on) for s in steps] == [
        ("s1", "projects.create", []),
        ("s2", "tasks.create", ["s1"]),
    ]
    assert steps[1].params["project_id"] == {"$from": "s1", "key": "id"}
    assert steps[0].params["slug"] == "gamma"
    existing = _plan('Añade la tarea "T2" al proyecto "Delta"')
    assert [s.tool for s in existing] == ["projects.find", "tasks.create"]


def test_cyber_plan_uses_existing_authorization_and_report_waits_for_runs() -> None:
    steps = _plan("Revisa los permisos de /srv y luego genera un informe de seguridad")
    assert [s.tool for s in steps] == ["cyber.authorization", "cyber.run_check", "cyber.report"]
    assert steps[1].params["authorization_id"] == {"$from": "s1", "key": "id"}
    assert steps[2].depends_on == ["s2"]
    assert all(s.module == "cyber" for s in steps)


def test_order_cycles_and_replanning() -> None:
    a = PlanStep("s1", "a", "x", {}, [], 1, "core", "")
    b = PlanStep("s2", "b", "x", {}, ["s1"], 2, "core", "")
    c = PlanStep("s3", "c", "x", {}, ["s2"], 3, "core", "")
    assert [s.id for s in order([c, b, a])] == ["s1", "s2", "s3"]
    with pytest.raises(PlanError, match="circulares"):
        order(
            [
                PlanStep("s1", "a", "x", {}, ["s2"], 1, "core", ""),
                PlanStep("s2", "b", "x", {}, ["s1"], 2, "core", ""),
            ]
        )
    with pytest.raises(PlanError, match="inexistentes"):
        order([PlanStep("s1", "a", "x", {}, ["s9"], 1, "core", "")])
    assert TaskPlanner.skip_dependents([a, b, c], "s1") == ["s2", "s3"]
    assert c.status is StepStatus.SKIPPED


def test_unknown_kind_cannot_be_planned() -> None:
    with pytest.raises(PlanError, match=r"media\.request"):  # módulo aún sin implementar
        _plan("Escribe un guion para YouTube")


def test_slugify() -> None:
    assert slugify("STANLEY Núcleo 2.0!") == "stanley-nucleo-2-0"
    assert slugify("!") == "proyecto-x"


def test_no_params_model() -> None:
    assert NoParams().model_dump() == {}
