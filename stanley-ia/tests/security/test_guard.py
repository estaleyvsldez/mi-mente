"""ToolGuard: el recorrido identificar → validar → permisos → riesgo → confirmar → ejecutar →
registrar, con sus caminos de rechazo."""

from __future__ import annotations

from typing import Any

import pytest

from stanley.security import GuardDenied, GuardRequest, InputRejected, Level, ToolGuard


class Audit:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def record(self, event: str, actor: str, **kw: Any) -> None:
        self.events.append({"event": event, "actor": actor, **kw})


def request(**kw: Any) -> GuardRequest[str]:
    base: dict[str, Any] = {
        "actor": "ana",
        "responsible": "ana",
        "module": "computer",
        "tool": "files.delete",
        "operation": "borrar x",
        "level": 1,
        "permission": Level.WRITE,
        "validate": lambda: None,
        "execute": lambda: "hecho",
    }
    base.update(kw)
    return GuardRequest(**base)


@pytest.fixture
def audit() -> Audit:
    return Audit()


def guard(audit: Audit, allowed: bool = True) -> ToolGuard:
    return ToolGuard(audit, lambda actor, module, level: allowed)  # type: ignore[arg-type]


def test_allowed_action_runs_and_is_recorded(audit: Audit) -> None:
    result = guard(audit).run(request())
    assert result.value == "hecho"
    assert audit.events[-1]["event"] == "tool_executed"
    assert audit.events[-1]["result"] == "ok"


def test_invalid_input_is_rejected_before_anything(audit: Audit) -> None:
    def bad() -> None:
        raise InputRejected("ruta fuera", category="path_traversal")

    executed: list[bool] = []
    with pytest.raises(GuardDenied) as info:
        guard(audit).run(request(validate=bad, execute=lambda: executed.append(True)))
    assert info.value.code == "path_traversal"
    assert executed == []
    assert audit.events[-1]["severity"] == "high"


@pytest.mark.parametrize("responsible", ["ai", "agent:x", "service:bot", ""])
def test_a_person_must_be_responsible(audit: Audit, responsible: str) -> None:
    with pytest.raises(GuardDenied) as info:
        guard(audit).run(request(responsible=responsible))
    assert info.value.code == "no_responsible"


def test_permission_is_checked(audit: Audit) -> None:
    with pytest.raises(GuardDenied) as info:
        guard(audit, allowed=False).run(request())
    assert info.value.code == "forbidden"


@pytest.mark.parametrize("approver", [None, "ai", "core", "agent:dev"])
def test_risky_actions_need_a_human_approval(audit: Audit, approver: str | None) -> None:
    with pytest.raises(GuardDenied) as info:
        guard(audit).run(request(level=3, approved_by=approver))
    assert info.value.code == "approval_required"
    assert guard(audit).run(request(level=3, approved_by="ana")).value == "hecho"


def test_execution_errors_are_recorded_and_propagated(audit: Audit) -> None:
    def boom() -> str:
        raise RuntimeError("fallo real")

    with pytest.raises(RuntimeError):
        guard(audit).run(request(execute=boom))
    assert audit.events[-1]["result"] == "error"


def test_threats_raise_the_recorded_severity(audit: Audit) -> None:
    threat = [{"category": "prompt_injection", "severity": "high", "rule": "x", "excerpt": ""}]
    guard(audit).run(request(threats=threat))
    assert audit.events[-1]["severity"] == "medium"
    assert audit.events[-1]["threats"] == threat
