"""Pruebas del Core Engine con herramientas DOBLES de prueba registradas como 'system.health'.

El motor aislado no tiene backend: la herramienta 'system.health' se registra aquí con distintos
comportamientos (fallos transitorios, lentitud, verificación falsa, nivel N2) para probar la
supervisión, la recuperación, la evaluación y el control humano.
"""

from __future__ import annotations

import threading
from typing import Any

import pytest

from stanley.contracts import AssistantReply
from stanley.core import ApprovalForbidden, CoreEngine, CoreError
from stanley.core.models import MissionStatus
from stanley.core.monitor import TransitionError
from stanley.core.tools import NoParams, ToolResult, ToolSpec
from stanley.kernel import Level

STATUS = "¿Cuál es el estado del sistema?"


def health_tool(run: Any, *, level: Level = Level.N0, verify: Any = None) -> ToolSpec:
    return ToolSpec(
        "system.health",
        "Salud (doble de prueba)",
        "doble de prueba",
        NoParams,
        "dict",
        level,
        "low",
        5,
        "core",
        run,
        verify=verify,
    )


def steps(mission: dict[str, Any]) -> dict[str, str]:
    return {s["tool"]: s["status"] for s in mission["plan"]}


def test_happy_path_records_everything(engine: CoreEngine) -> None:
    engine.tools.register(
        health_tool(
            lambda p, c: ToolResult({"db": "ok"}, "BD OK", {"verified": True, "detail": "ping"})
        )
    )
    mission = engine.submit(STATUS)
    assert mission["status"] == "COMPLETED"
    assert steps(mission) == {"system.health": "COMPLETED", "system.modules": "COMPLETED"}
    assert mission["evaluation"]["success"] is True
    kinds = {d["kind"] for d in mission["decisions"]}
    assert {"model", "interpretation", "plan", "tool"} <= kinds
    events = [e["event"] for e in mission["events"]]
    assert events.count("step_status") >= 4
    assert engine.get(mission["id"])["status"] == "COMPLETED"  # persistido
    assert mission["context"]["memory"]["available"] is False


def test_transient_errors_are_retried_with_limits(engine: CoreEngine) -> None:
    calls = {"n": 0}

    def flaky(p: Any, c: Any) -> ToolResult:
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("BD ocupada")
        return ToolResult({}, "OK al tercer intento", {"verified": True})

    engine.tools.register(health_tool(flaky))
    mission = engine.submit(STATUS)
    health = next(s for s in mission["plan"] if s["tool"] == "system.health")
    assert (mission["status"], health["attempts"]) == ("COMPLETED", 3)
    assert sum(d["kind"] == "retry" for d in mission["decisions"]) == 2
    assert sum(e["event"] == "incident" for e in mission["events"]) == 2


def test_no_infinite_retries(engine: CoreEngine) -> None:
    calls = {"n": 0}

    def always_down(p: Any, c: Any) -> ToolResult:
        calls["n"] += 1
        raise TimeoutError("sin respuesta")

    engine.tools.register(health_tool(always_down))
    mission = engine.submit(STATUS)
    assert mission["status"] == "FAILED"
    assert calls["n"] == 3  # max_attempts
    assert any("Límite de 3 intentos" in d["reason"] for d in mission["decisions"])


def test_non_recoverable_errors_are_not_retried(engine: CoreEngine) -> None:
    calls = {"n": 0}

    def bad(p: Any, c: Any) -> ToolResult:
        calls["n"] += 1
        raise ValueError("dato imposible")

    engine.tools.register(health_tool(bad))
    mission = engine.submit(STATUS)
    assert calls["n"] == 1
    assert "reintentar no lo arreglaría" in next(
        s["error"] for s in mission["plan"] if s["tool"] == "system.health"
    )


def test_answer_without_evidence_is_not_success(engine: CoreEngine) -> None:
    engine.tools.register(
        health_tool(
            lambda p, c: ToolResult({"db": "ok"}, "dice que sí"),
            verify=lambda result, params: (False, "al comprobarlo, no era cierto"),
        )
    )
    mission = engine.submit(STATUS)
    assert mission["status"] == "FAILED"
    assert "verificación falló" in next(
        s["error"] for s in mission["plan"] if s["tool"] == "system.health"
    )
    assert mission["evaluation"]["success"] is False


def test_sensitive_tool_waits_for_human_approval(engine: CoreEngine) -> None:
    engine.tools.register(
        health_tool(lambda p, c: ToolResult({}, "hecho", {"verified": True}), level=Level.N2)
    )
    mission = engine.submit(STATUS, actor="ai")
    assert mission["status"] == "WAITING_APPROVAL"
    waiting = next(s for s in mission["plan"] if s["status"] == "WAITING_APPROVAL")
    with pytest.raises(ApprovalForbidden):
        engine.approve(mission["id"], waiting["id"], "ai")
    with pytest.raises(CoreError, match="no está esperando"):
        engine.approve(mission["id"], "s2", "Stanley")
    done = engine.approve(mission["id"], waiting["id"], "Stanley")
    assert done["status"] == "COMPLETED"
    assert any(d["kind"] == "approval" and "Stanley" in d["reason"] for d in done["decisions"])


def test_cancel_running_mission_between_steps(engine: CoreEngine) -> None:
    started, release = threading.Event(), threading.Event()

    def slow(p: Any, c: Any) -> ToolResult:
        started.set()  # el paso 1 ya está en ejecución
        release.wait(5)
        return ToolResult({}, "lenta", {"verified": True})

    engine.tools.register(health_tool(slow))
    mission = engine.submit(STATUS, wait=False)
    assert started.wait(5)
    assert engine.get(mission["id"])["status"] == "RUNNING"
    engine.cancel(mission["id"], "Stanley")
    release.set()
    final = engine.wait(mission["id"])
    assert final["status"] == "CANCELLED"
    # el paso en curso termina (no se mata un hilo a medias); el siguiente ya no empieza
    assert steps(final) == {"system.health": "COMPLETED", "system.modules": "CANCELLED"}


def test_cancel_before_first_step(engine: CoreEngine) -> None:
    engine.tools.register(health_tool(lambda p, c: ToolResult({}, "x", {"verified": True})))
    mission = engine.submit(STATUS, auto_run=False)
    engine.monitor.request_cancel(mission["id"])  # como si llegara justo al arrancar
    final = engine.run(mission["id"])
    assert final["status"] == "CANCELLED"
    assert set(steps(final).values()) == {"CANCELLED"}


def test_cancel_pending_mission(engine: CoreEngine) -> None:
    engine.tools.register(health_tool(lambda p, c: ToolResult({}, "x", {"verified": True})))
    mission = engine.submit(STATUS, auto_run=False)
    assert mission["status"] == "PENDING"
    assert mission["response"].startswith("Plan listo")
    cancelled = engine.cancel(mission["id"], "Stanley")
    assert cancelled["status"] == "CANCELLED"
    assert set(steps(cancelled).values()) == {"CANCELLED"}
    assert engine.run(mission["id"])["status"] == "CANCELLED"  # no se reanuda


def test_unavailable_tool_fails_cleanly(engine: CoreEngine) -> None:
    mission = engine.submit(STATUS)  # sin backend: 'system.health' no está registrada
    assert mission["status"] == "FAILED"
    assert "no registrada" in next(
        s["error"] for s in mission["plan"] if s["tool"] == "system.health"
    )


def test_cyber_unavailable_without_module(engine: CoreEngine) -> None:
    mission = engine.submit("Revisa la configuración de STANLEY")
    assert mission["status"] == "FAILED"
    assert "no disponible" in mission["plan"][0]["error"]


def test_clarification_and_unsupported_execute_nothing(engine: CoreEngine) -> None:
    unclear = engine.submit("hazme un café")
    assert unclear["status"] == "NEEDS_CLARIFICATION"
    assert unclear["plan"] == []
    unsupported = engine.submit("Haz un backtest de trading")
    assert unsupported["status"] == "FAILED"
    assert unsupported["outcome"] == "unsupported"
    assert "quant" in unsupported["response"]


def test_monitor_rejects_invalid_transitions(engine: CoreEngine) -> None:
    mission = {"status": "COMPLETED", "events": []}
    with pytest.raises(TransitionError):
        engine.monitor.transition(mission, MissionStatus.RUNNING, "volver a empezar")


def test_contract_and_context(engine: CoreEngine) -> None:
    engine.tools.register(health_tool(lambda p, c: ToolResult({}, "x", {"verified": True})))
    reply = engine.handle_message("conv-1", "¿Qué puedes hacer?")
    assert isinstance(reply, AssistantReply)
    assert reply.metadata["status"] == "COMPLETED"
    history = engine.context.history("conv-1")
    assert [h["role"] for h in history] == ["user", "assistant"]
    with pytest.raises(CoreError):
        engine.submit("   ")
    with pytest.raises(CoreError, match="desconocida"):
        engine.get("msn_no_existe")
    capabilities = engine.capabilities()
    assert capabilities["model_providers"] == []  # ningún proveedor conectado
