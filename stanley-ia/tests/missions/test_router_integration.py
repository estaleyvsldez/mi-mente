"""Integración de los agentes con el Model Router (prueba obligatoria 11).

AVISO: el proveedor de modelos de esta prueba es SIMULADO (``SimulatedHttp_SOLO_PRUEBAS``):
reproduce el formato documentado de la API compatible con OpenAI. Esta prueba verifica el código
de integración (selección por capacidad, tokens, fallback, archivos guardados), NO que STANLEY
esté conectado a un proveedor real. Hoy no hay ninguno conectado.
"""

from __future__ import annotations

from pathlib import Path

from stanley.missions.models import MissionCreate
from stanley.router import ModelRouter
from stanley.router.config import default_config
from tests.missions.conftest import Env, by_key
from tests.router.conftest import GROQ, OPENROUTER
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, openai_chat, reply

TEST_ENV = {
    "STANLEY_GROQ_API_KEY": "clave-prueba",  # pragma: allowlist secret
    "STANLEY_OPENROUTER_API_KEY": "otra",  # pragma: allowlist secret
}


def simulated_router(env: Env, http: SimulatedHttp_SOLO_PRUEBAS) -> ModelRouter:
    router = ModelRouter(env.tmp / "router-sim", audit=env.audit, transport=http, environ=TEST_ENV)
    data = default_config().model_dump(mode="json")
    for name in ("groq", "openrouter"):
        data["providers"][name]["enabled"] = True
    data["budget"]["unknown_price"] = "allow"
    data["models"] = [
        {
            "provider": "groq",
            "model_id": "llama-a",
            "capabilities": ["trading", "analysis"],
            "quality": 4,
        },
        {"provider": "openrouter", "model_id": "otro/m", "capabilities": ["trading"]},
    ]
    router.config_manager.update(data)
    http.on(
        "GET", f"{GROQ}/models", reply(200, {"data": [{"id": "llama-a", "context_window": 8192}]})
    )
    http.on(
        "GET",
        f"{OPENROUTER}/models",
        reply(200, {"data": [{"id": "otro/m", "context_length": 8192}]}),
    )
    router.refresh()
    return router


def test_11_agents_use_router_with_fallback(env: Env, prices: Path) -> None:
    http = SimulatedHttp_SOLO_PRUEBAS()
    router = simulated_router(env, http)
    # el primer proveedor agota su cuota: el Router cambia de modelo y la tarea sigue
    http.on(
        "POST", f"{GROQ}/chat/completions", reply(429, {"error": {"code": "insufficient_quota"}})
    )
    http.on(
        "POST",
        f"{OPENROUTER}/chat/completions",
        openai_chat("La estrategia rinde menos que comprar y mantener.", prompt=300, completion=40),
    )
    from stanley.missions import MissionEngine

    engine = MissionEngine(env.db, env.settings, audit=env.audit, router=router, memory=env.memory)
    engine.boot()
    try:
        mission = engine.create(
            MissionCreate(
                objective="Analiza los datos de precios y evalúa una estrategia",
                inputs={"data_file": str(prices)},
            ),
            actor="Stanley",
        )
        mission = engine.wait(mission["id"], 60)
        task = next(t for t in by_key(mission).values() if t["action"] == "model.complete")
        assert task["status"] == "COMPLETED"
        assert task["model_used"] == "openrouter/otro/m"
        assert task["tokens"] == 340
        assert task["result"]["data"]["switches"][0]["from"] == "groq/llama-a"
        assert mission["tokens_used"] == 340
        assert mission["models_used"] == ["openrouter/otro/m"]
        sent = http.to("openrouter.ai/api/v1/chat")[-1].body
        assert sent is not None
        prompt = str(sent["messages"])
        assert "Trading Agent" not in prompt or "Nunca operes con dinero real" in prompt
        assert "Estadística descriptiva" in prompt  # resultados de las tareas previas
        report = Path(mission["workspace"]) / "informes" / "analisis.md"
        assert "comprar y mantener" in report.read_text(encoding="utf-8")
        agents = {a["id"]: a for a in engine.agents()}
        assert agents["trading"]["last_model_used"] == "openrouter/otro/m"
        # un agente con modelo fijo usa ese modelo (estrategia «specific»)
        engine.update_agent("trading", model_key="groq/llama-a")
        http.on("POST", f"{GROQ}/chat/completions", openai_chat("Análisis con modelo fijo"))
        again = engine.wait(
            engine.create(
                MissionCreate(
                    objective="Analiza los datos de precios y evalúa una estrategia",
                    inputs={"data_file": str(prices)},
                ),
                actor="Stanley",
            )["id"],
            60,
        )
        fixed = next(t for t in again["tasks"] if t["action"] == "model.complete")
        # groq sigue en espera por la cuota agotada: el Router lo respeta y cambia de modelo
        assert fixed["model_used"] == "openrouter/otro/m"
        assert fixed["result"]["data"]["switches"][0]["from"] == "groq/llama-a"
        router.ratelimit.clear("provider:groq")  # la cuota se recupera
        third = engine.wait(
            engine.create(
                MissionCreate(
                    objective="Analiza los datos de precios y evalúa una estrategia",
                    inputs={"data_file": str(prices)},
                ),
                actor="Stanley",
            )["id"],
            60,
        )
        fixed = next(t for t in third["tasks"] if t["action"] == "model.complete")
        assert fixed["model_used"] == "groq/llama-a"
        assert fixed["output"] == "Análisis con modelo fijo"
    finally:
        engine.close()
        router.close()
