"""Model Registry, Capability Analyzer y Model Selector."""

from __future__ import annotations

from typing import Any

from stanley.router import ModelRouter
from stanley.router.capabilities import analyze, match
from stanley.router.models import ModelInfo
from tests.router.conftest import GROQ, OPENROUTER, RouterFactory, setup_two_providers
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, reply

MODELS = [
    # el usuario declara (con fuente) lo que el listado no informa
    {
        "provider": "groq",
        "model_id": "llama-a",
        "capabilities": ["programming", "reasoning"],
        "quality": 4,
        "pricing": {
            "input_per_mtok": 0.5,
            "output_per_mtok": 0.8,
            "source": "usuario",
            "reference": "página de precios de Groq",
        },
    },
    {
        "provider": "openrouter",
        "model_id": "vendor/model-b",
        "capabilities": ["writing", "analysis"],
        "quality": 3,
    },
]


def router_with_models(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, **kw: Any
) -> ModelRouter:
    setup_two_providers(http)
    rt = make_router(models=MODELS, **kw)
    report = rt.refresh()
    assert report["providers"]["groq"]["added"] == 1
    assert report["providers"]["openrouter"]["added"] == 2
    return rt


def test_registry_stores_only_real_or_declared_data(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = router_with_models(make_router, http)
    llama = rt.registry.get("groq/llama-a")
    assert llama is not None
    assert llama.context_window == 131072
    assert llama.context_source == "proveedor"
    assert llama.capabilities == {"programming": "usuario", "reasoning": "usuario"}
    assert llama.pricing is not None
    assert llama.pricing.source == "usuario"
    assert llama.last_verified
    assert llama.status == "available"
    b = rt.registry.get("openrouter/vendor/model-b")
    assert b is not None
    assert b.pricing is not None
    assert (b.pricing.input_per_mtok, b.pricing.source) == (1.0, "proveedor")
    assert b.capabilities["vision"] == "proveedor"
    assert b.capabilities["writing"] == "usuario"
    free = rt.registry.get("openrouter/vendor/model-free:free")
    assert free is not None
    assert free.free is True
    assert "precio 0" in free.free_source
    assert free.quality is None  # nada inventado


def test_retired_models_and_updates(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = router_with_models(make_router, http)
    rt.registry.record_call("groq/llama-a", ok=True, latency_ms=400, output_tokens=40)
    http.on("GET", f"{GROQ}/models", reply(200, {"data": [{"id": "llama-nuevo"}]}))
    report = rt.refresh("groq")["providers"]["groq"]
    assert (report["added"], report["retired"]) == (1, 1)
    old = rt.registry.get("groq/llama-a")
    assert old is not None
    assert old.status == "retired"
    assert "listado" in old.notes
    assert old.avg_latency_ms == 400  # el historial medido se conserva
    assert "groq/llama-a" not in rt.available_models()


def test_measured_data_updates(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = router_with_models(make_router, http)
    for latency in (1000, 500, 500):
        rt.registry.record_call("groq/llama-a", ok=True, latency_ms=latency, output_tokens=100)
    rt.registry.record_call("groq/llama-a", ok=False, latency_ms=0, output_tokens=None)
    info = rt.registry.get("groq/llama-a")
    assert info is not None
    assert (info.calls, info.successes, info.success_rate) == (4, 3, 0.75)
    assert info.avg_latency_ms is not None
    assert 500 < info.avg_latency_ms < 1000
    assert info.capabilities["general"] == "medido"
    assert info.output_tokens_per_s == 200.0


def _info(**kw: Any) -> ModelInfo:
    return ModelInfo(key="p/m", name="m", provider="p", model_id="m", **kw)


def test_capability_analyzer() -> None:
    simple = analyze("general", "hola", est_input_tokens=2)
    assert simple.complexity == "simple"
    complex_ = analyze("programming", "Diseña la arquitectura y optimiza", est_input_tokens=20)
    assert complex_.complexity == "complex"
    assert analyze("research", "x", est_input_tokens=10).long_context
    assert analyze("general", "x", est_input_tokens=5, complexity="complex").complexity == "complex"
    prog = analyze("programming", "x", est_input_tokens=5)
    assert match(_info(capabilities={"programming": "usuario"}), prog).score == 1.0
    assert (
        match(_info(capabilities={"programming": "usuario", "reasoning": "medido"}), prog).score
        == 1.0
    )
    assert match(_info(capabilities={"general": "medido"}), prog).score == 0.3
    assert match(_info(), prog).score == 0.1
    assert match(_info(), simple).score == 0.5  # chat sin verificar
    trading = analyze("trading", "x", est_input_tokens=5)
    assert match(_info(capabilities={"math": "usuario"}), trading).score > 0.9


def test_selection_by_task_uses_declared_capabilities_not_names(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = router_with_models(make_router, http)
    prog = analyze("programming", "escribe una función", est_input_tokens=10)
    sel = rt.selector.select(prog, "recommended", max_output=256, sensitive=False)
    assert sel.ranked[0].model.key == "groq/llama-a"
    assert "'programming' (usuario)" in sel.ranked[0].reasons[0]
    writing = analyze("writing", "redacta un correo", est_input_tokens=10)
    sel = rt.selector.select(writing, "recommended", max_output=256, sensitive=False)
    assert sel.ranked[0].model.key == "openrouter/vendor/model-b"


def test_strategies_cheapest_fastest_most_capable(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = router_with_models(make_router, http)
    rt.registry.record_call("openrouter/vendor/model-b", ok=True, latency_ms=300, output_tokens=5)
    rt.registry.record_call("groq/llama-a", ok=True, latency_ms=900, output_tokens=5)
    general = analyze("general", "hola", est_input_tokens=3)
    pick = {
        s: rt.selector.select(general, s, max_output=128, sensitive=False).ranked[0].model.key
        for s in ("cheapest", "fastest", "most_capable")
    }
    assert pick["cheapest"] == "openrouter/vendor/model-free:free"
    assert pick["fastest"] == "openrouter/vendor/model-b"
    assert pick["most_capable"] == "groq/llama-a"  # calidad 4 declarada
    sel = rt.selector.select(
        general, "specific", max_output=128, sensitive=False, specific="openrouter/vendor/model-b"
    )
    assert sel.ranked[0].model.key == "openrouter/vendor/model-b"
    assert sel.ranked[0].reasons[0] == "modelo solicitado expresamente"


def test_complexity_changes_priorities(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = router_with_models(make_router, http)
    simple = analyze("general", "hola", est_input_tokens=3)
    hard = analyze("general", "hola", est_input_tokens=3, complexity="complex")
    s1 = rt.selector.select(simple, "recommended", max_output=128, sensitive=False)
    s2 = rt.selector.select(hard, "recommended", max_output=128, sensitive=False)
    assert s1.ranked[0].model.key == "openrouter/vendor/model-free:free"  # economía
    assert s2.ranked[0].model.key == "groq/llama-a"  # calidad
    assert any("sencilla" in n for n in s1.notes)
    assert any("compleja" in n for n in s2.notes)


def test_exclusions_are_explained(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = router_with_models(make_router, http, budget={"unknown_price": "block"})
    general = analyze("general", "x", est_input_tokens=3)
    sel = rt.selector.select(general, "recommended", max_output=128, sensitive=True)
    assert "sensible" in sel.excluded["groq/llama-a"]
    vision = analyze("vision", "x", est_input_tokens=3)
    sel = rt.selector.select(vision, "recommended", max_output=128, sensitive=False)
    assert [c.model.key for c in sel.ranked] == ["openrouter/vendor/model-b"]
    assert "imágenes" in sel.excluded["groq/llama-a"]
    sel = rt.selector.select(general, "recommended", max_output=40_000, sensitive=False)
    assert "insuficiente" in sel.excluded["openrouter/vendor/model-free:free"]
    big = analyze("general", "x", est_input_tokens=5000)
    http.on(
        "GET",
        f"{OPENROUTER}/models",
        reply(
            200, {"data": [{"id": "sin/ventana", "pricing": {"prompt": "0", "completion": "0"}}]}
        ),
    )
    rt.refresh("openrouter")
    sel = rt.selector.select(big, "recommended", max_output=128, sensitive=False)
    assert "desconocida" in sel.excluded["openrouter/sin/ventana"]


def test_unknown_price_blocked_by_default_policy(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    http.on("GET", f"{GROQ}/models", reply(200, {"data": [{"id": "sin-precio"}]}))
    rt = make_router(enable=("groq",), budget={"unknown_price": "block"})
    rt.refresh()
    reason = rt.selector.exclusion(
        rt.registry.all()[0],
        analyze("general", "x", est_input_tokens=1),
        max_output=16,
        sensitive=False,
    )
    assert reason is not None
    assert "precio desconocido" in reason


def test_preferred_models_and_preferred_only(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = router_with_models(
        make_router,
        http,
        preferred_models=["openrouter/vendor/model-b"],
        fallback={"strategy": "preferred_only"},
    )
    general = analyze("general", "x", est_input_tokens=3)
    sel = rt.selector.select(general, "recommended", max_output=128, sensitive=False)
    assert [c.model.key for c in sel.ranked] == ["openrouter/vendor/model-b"]
    assert "preferido" in " ".join(sel.ranked[0].reasons)
    assert "preferred_only" in sel.excluded["groq/llama-a"]
