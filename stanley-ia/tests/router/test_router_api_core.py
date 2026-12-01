"""API /api/v1/router (backend real) e integración con STANLEY CORE."""

from __future__ import annotations

from pathlib import Path

from stanley.contracts import ModuleRegistry
from stanley.core import CoreEngine
from stanley.core.models import Capability
from stanley.core.reasoning import ModelRequest, ReasoningCoordinator
from stanley.core.recovery import RetryPolicy
from stanley.kernel import AuditLog
from stanley.router import ModelRouter
from stanley.router.core_bridge import RouterModelProvider
from tests.router.conftest import GROQ, OPENROUTER, RouterFactory, setup_two_providers
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, openai_chat, reply


def core_with_router(tmp_path: Path, rt: ModelRouter) -> CoreEngine:
    reasoning = ReasoningCoordinator([RouterModelProvider(rt)])
    return CoreEngine(
        tmp_path / "core",
        ModuleRegistry(),
        audit=AuditLog(tmp_path / "audit.jsonl"),
        reasoning=reasoning,
        retry=RetryPolicy(base_delay_s=0),
        sleep=lambda _: None,
    )


def test_core_uses_router_for_unknown_instructions(
    tmp_path: Path, make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    setup_two_providers(http)
    rt = make_router(
        models=[{"provider": "groq", "model_id": "llama-a", "capabilities": ["analysis"]}]
    )
    rt.refresh()
    bridge = RouterModelProvider(rt)
    assert Capability.ANALYSIS in bridge.capabilities
    http.on("POST", f"{GROQ}/chat/completions", openai_chat('{"kind": "system.status"}'))
    core = core_with_router(tmp_path, rt)
    try:
        mission = core.submit("Dime cómo va la plataforma, porfa", wait=True)
    finally:
        core.close()
    assert mission["intent"]["source"].startswith("model:model_router:groq")
    assert [s["tool"] for s in mission["plan"]] == ["system.health", "system.modules"]
    model_decision = next(d for d in mission["decisions"] if d["kind"] == "model")
    assert model_decision["choice"] == "model_router"
    usage = rt.usage.summary()["total"]
    assert usage["requests"] == 1  # CORE consumió una llamada registrada


def test_core_strategies_and_metadata(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    setup_two_providers(http)
    rt = make_router(
        models=[
            {"provider": "groq", "model_id": "llama-a", "capabilities": ["trading"], "quality": 5}
        ]
    )
    rt.refresh()
    http.on("POST", f"{OPENROUTER}/chat/completions", openai_chat("análisis"))
    http.on("POST", f"{GROQ}/chat/completions", openai_chat("análisis caro"))
    bridge = RouterModelProvider(rt)
    # la capacidad va primero: el más barato COMPATIBLE es el que declara 'trading'
    out = bridge.complete(ModelRequest(Capability.TRADING, "analiza", strategy="cheapest"))
    assert out.model == "groq/llama-a"
    assert {"reason", "status", "cost", "budget", "switches", "errors"} <= set(out.metadata)
    out = bridge.complete(
        ModelRequest(
            Capability.TRADING,
            "analiza",
            strategy="specific",
            model="openrouter/vendor/model-free:free",
        )
    )
    assert out.model == "openrouter/vendor/model-free:free"


def test_core_falls_back_to_rules_when_router_fails(
    tmp_path: Path, make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    setup_two_providers(http)
    rt = make_router(
        enable=("groq",),
        models=[{"provider": "groq", "model_id": "llama-a", "capabilities": ["analysis"]}],
        fallback={"enabled": False, "max_retries_same_model": 0},
    )
    rt.refresh()
    http.on("POST", f"{GROQ}/chat/completions", reply(500, {}))
    core = core_with_router(tmp_path, rt)
    try:
        mission = core.submit("Dime cómo va la plataforma, porfa", wait=True)
    finally:
        core.close()
    assert mission["status"] == "NEEDS_CLARIFICATION"  # sin modelo: reglas, sin inventar
    assert "model_router" in core.reasoning.last_error
