from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from stanley.kernel import AuditLog
from stanley.router import ModelRouter
from stanley.router.config import default_config
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, reply

GROQ = "https://api.groq.com/openai/v1"
OPENROUTER = "https://openrouter.ai/api/v1"
ANTHROPIC = "https://api.anthropic.com/v1"
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
OLLAMA = "http://127.0.0.1:11434"
# Valores de prueba (no son claves reales)
ENV = {
    "STANLEY_GROQ_API_KEY": "gsk_clavedepruebanoreal0001",  # pragma: allowlist secret
    "STANLEY_OPENROUTER_API_KEY": "clave-prueba-openrouter",  # pragma: allowlist secret
    "STANLEY_ANTHROPIC_API_KEY": "clave-prueba-anthropic",  # pragma: allowlist secret
    "STANLEY_GEMINI_API_KEY": "clave-prueba-gemini",  # pragma: allowlist secret
    "ANTHROPIC_API_KEY": "clave-de-otro-programa",  # pragma: allowlist secret
}


@dataclass
class Clock:
    now: float = 1_000_000.0
    sleeps: list[float] = field(default_factory=list)

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def http() -> SimulatedHttp_SOLO_PRUEBAS:
    return SimulatedHttp_SOLO_PRUEBAS()


@pytest.fixture
def clock() -> Clock:
    return Clock()


RouterFactory = Callable[..., ModelRouter]


@pytest.fixture
def make_router(
    tmp_path: Path, http: SimulatedHttp_SOLO_PRUEBAS, clock: Clock
) -> Iterator[RouterFactory]:
    routers: list[ModelRouter] = []

    def factory(
        enable: tuple[str, ...] = ("groq", "openrouter"),
        environ: dict[str, str] | None = None,
        **changes: Any,
    ) -> ModelRouter:
        home = tmp_path / f"router{len(routers)}"
        rt = ModelRouter(
            home,
            audit=AuditLog(tmp_path / "audit.jsonl"),
            transport=http,
            environ=ENV if environ is None else environ,
            clock=clock,
            sleep=clock.sleep,
        )
        data = default_config().model_dump(mode="json")
        for name in enable:
            data["providers"][name]["enabled"] = True
        data["budget"]["unknown_price"] = "allow"
        data.update(changes)
        rt.config_manager.update(data)
        routers.append(rt)
        return rt

    yield factory
    for rt in routers:
        rt.close()


def groq_models(*items: dict[str, Any]) -> Any:
    return reply(200, {"object": "list", "data": list(items)})


def setup_two_providers(http: SimulatedHttp_SOLO_PRUEBAS) -> None:
    """Groq (contexto informado, sin precio) y OpenRouter (precio y modalidades informados)."""
    http.on(
        "GET",
        f"{GROQ}/models",
        groq_models({"id": "llama-a", "context_window": 131072, "active": True}),
    )
    http.on(
        "GET",
        f"{OPENROUTER}/models",
        reply(
            200,
            {
                "data": [
                    {
                        "id": "vendor/model-b",
                        "name": "Model B",
                        "context_length": 65536,
                        "pricing": {"prompt": "0.000001", "completion": "0.000002"},
                        "architecture": {
                            "input_modalities": ["text", "image"],
                            "output_modalities": ["text"],
                        },
                        "supported_parameters": ["tools", "response_format"],
                    },
                    {
                        "id": "vendor/model-free:free",
                        "name": "Model Free",
                        "context_length": 32768,
                        "pricing": {"prompt": "0", "completion": "0"},
                        "architecture": {
                            "input_modalities": ["text"],
                            "output_modalities": ["text"],
                        },
                    },
                ]
            },
        ),
    )
