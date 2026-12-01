"""API /api/v1/router con el backend real."""

from __future__ import annotations

from fastapi.testclient import TestClient

from stanley.router import ModelRouter
from tests.backend.conftest import API, data
from tests.router.conftest import GROQ
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, openai_chat, reply

R = f"{API}/router"
FAKE_KEY = "gsk_unaclavedeverdad12345"  # pragma: allowlist secret - valor de prueba


def test_api_without_providers_is_honest(client: TestClient) -> None:
    status = data(client.get(f"{R}/status"))
    assert status["providers_usable"] == []
    assert status["models_eligible"] == []
    assert status["models_registered"] == 0
    providers = data(client.get(f"{R}/providers"))
    assert {p["name"] for p in providers} >= {"openai", "anthropic", "gemini", "ollama"}
    assert all(not p["enabled"] and not p["usable"] for p in providers)
    response = client.post(f"{R}/complete", json={"prompt": "hola"})
    assert response.status_code == 503
    assert "No hay ningún proveedor utilizable" in data(response)["message"]
    assert data(client.post(f"{R}/models/refresh", json={}))["providers"] == {}
    assert client.post(f"{R}/models/refresh", json={"provider": "nadie"}).status_code == 404
    assert client.get(f"{R}/models/groq/x").status_code == 404
    assert data(client.get(f"{R}/usage"))["total"] == {"requests": 0}
    assert data(client.get(f"{R}/budget"))["daily_limit_usd"] == 1.0
    assert data(client.get(f"{R}/health"))["cooldowns"] == []
    assert data(client.post(f"{R}/health/check", json={})) == {}
    assert data(client.get(f"{R}/health/history")) == []
    assert data(client.get(f"{R}/usage/history")) == []
    assert data(client.get(f"{R}/models")) == []


def test_api_config_validation_and_budget_approval(client: TestClient) -> None:
    config = data(client.get(f"{R}/config"))
    config["providers"]["groq"]["enabled"] = True
    config["weights"]["quality"] = 0.9
    updated = client.put(f"{R}/config", json=config)
    assert updated.status_code == 200
    assert data(updated)["weights"]["quality"] == 0.9
    bad = dict(
        config,
        providers={
            **config["providers"],
            "groq": {**config["providers"]["groq"], "api_key_env": FAKE_KEY},
        },
    )  # pragma: allowlist secret
    response = client.put(f"{R}/config", json=bad)
    assert response.status_code == 422
    assert "gsk_" not in response.text
    assert client.put(f"{R}/config", json={"x": 1}).status_code == 422
    assert client.post(f"{R}/complete", json={"prompt": "a", "task_type": "x"}).status_code == 422
    denied = client.post(f"{R}/budget/approve", json={"approved_by": "ai", "extra_usd": 1})
    assert denied.status_code == 403
    granted = client.post(f"{R}/budget/approve", json={"approved_by": "Stanley", "extra_usd": 2})
    assert data(granted)["extra_usd"] == 2
    assert data(client.get(f"{R}/budget"))["remaining_day_usd"] == 3.0


def test_api_complete_with_configured_provider(
    client: TestClient,
) -> None:
    http = SimulatedHttp_SOLO_PRUEBAS()
    rt = client.app.state.stanley.modules.get("model_router")  # type: ignore[attr-defined]
    assert isinstance(rt, ModelRouter)
    rt.providers._transport = http  # SOLO PRUEBAS: transporte simulado
    rt.credentials._environ = {"STANLEY_GROQ_API_KEY": "clave-prueba"}  # pragma: allowlist secret
    config = data(client.get(f"{R}/config"))
    config["providers"]["groq"]["enabled"] = True
    config["budget"]["unknown_price"] = "allow"
    client.put(f"{R}/config", json=config)
    http.on(
        "GET", f"{GROQ}/models", reply(200, {"data": [{"id": "llama-a", "context_window": 8192}]})
    )
    http.on("POST", f"{GROQ}/chat/completions", openai_chat("hola desde groq"))
    assert data(client.post(f"{R}/models/refresh", json={}))["providers"]["groq"]["added"] == 1
    assert data(client.get(f"{R}/models/groq/llama-a"))["context_window"] == 8192
    response = client.post(f"{R}/complete", json={"prompt": "hola", "strategy": "fastest"})
    assert response.status_code == 200
    result = data(response)
    assert (result["result"], result["model"]) == ("hola desde groq", "groq/llama-a")
    assert data(client.get(f"{R}/usage"))["total"]["requests"] == 1
    assert "clave-prueba" not in client.get(f"{R}/status").text
    assert data(client.post(f"{R}/health/check", json={"provider": "groq"}))["groq"]["status"] == (
        "available"
    )
