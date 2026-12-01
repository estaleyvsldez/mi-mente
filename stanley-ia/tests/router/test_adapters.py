"""Adaptadores: formato oficial de petición/respuesta y clasificación de errores."""

from __future__ import annotations

import pytest

from stanley.router.config import default_config
from stanley.router.models import ChatMessage, ErrorKind, ProviderError, ProviderRequest
from stanley.router.providers import (
    AnthropicAdapter,
    GeminiAdapter,
    OllamaAdapter,
    OpenAICompatibleAdapter,
)
from stanley.router.secrets import Secret
from stanley.router.transport import TransportError
from tests.router.conftest import ANTHROPIC, GEMINI, GROQ, OLLAMA, OPENROUTER
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, openai_chat, reply

KEY = Secret("clave-prueba")  # pragma: allowlist secret
MSGS = [ChatMessage("system", "sé breve"), ChatMessage("user", "hola")]


def adapter(kind: str, http: SimulatedHttp_SOLO_PRUEBAS, name: str = "") -> object:
    config = default_config().providers
    cls = {
        "groq": OpenAICompatibleAdapter,
        "openrouter": OpenAICompatibleAdapter,
        "openai": OpenAICompatibleAdapter,
        "anthropic": AnthropicAdapter,
        "gemini": GeminiAdapter,
        "ollama": OllamaAdapter,
    }[kind]
    return cls(name or kind, config[kind], None if kind == "ollama" else KEY, http)


def test_openai_compatible_request_response_and_discovery(http: SimulatedHttp_SOLO_PRUEBAS) -> None:
    http.on("POST", f"{GROQ}/chat/completions", openai_chat("hola!", prompt=9, completion=3))
    groq = adapter("groq", http)
    assert isinstance(groq, OpenAICompatibleAdapter)
    out = groq.complete(ProviderRequest("llama-a", MSGS, max_tokens=50, json_mode=True))
    assert (out.text, out.input_tokens, out.output_tokens, out.finish_reason) == (
        "hola!",
        9,
        3,
        "stop",
    )
    call = http.calls[-1]
    assert call.headers == {"Authorization": "Bearer clave-prueba"}
    assert call.body == {
        "model": "llama-a",
        "messages": [
            {"role": "system", "content": "sé breve"},
            {"role": "user", "content": "hola"},
        ],
        "max_tokens": 50,
        "response_format": {"type": "json_object"},
    }
    http.on("POST", "https://api.openai.com/v1/chat/completions", openai_chat("x"))
    openai = adapter("openai", http)
    assert isinstance(openai, OpenAICompatibleAdapter)
    openai.complete(ProviderRequest("m", MSGS, max_tokens=20))
    assert http.calls[-1].body["max_completion_tokens"] == 20  # type: ignore[index]


def test_openrouter_discovery_reads_real_prices_modalities_and_free_models(
    http: SimulatedHttp_SOLO_PRUEBAS,
) -> None:
    from tests.router.conftest import setup_two_providers

    setup_two_providers(http)
    router = adapter("openrouter", http)
    assert isinstance(router, OpenAICompatibleAdapter)
    paid, free = router.list_models()
    assert (paid.input_per_mtok, paid.output_per_mtok, paid.context_window) == (1.0, 2.0, 65536)
    assert set(paid.capabilities) == {"tools", "json", "vision"}
    assert (free.input_per_mtok, free.output_per_mtok) == (0.0, 0.0)
    http.on("POST", f"{OPENROUTER}/chat/completions", openai_chat("ok", usage={"cost": 0.00042}))
    assert router.complete(ProviderRequest("vendor/model-b", MSGS)).reported_cost_usd == 0.00042


def test_anthropic_format(http: SimulatedHttp_SOLO_PRUEBAS) -> None:
    http.on(
        "POST",
        f"{ANTHROPIC}/messages",
        reply(
            200,
            {
                "content": [{"type": "text", "text": "hola"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 12, "output_tokens": 4},
                "model": "m",
            },
        ),
    )
    http.on(
        "GET",
        f"{ANTHROPIC}/models?limit=1000",
        reply(200, {"data": [{"id": "m", "display_name": "Modelo M"}]}),
    )
    anth = adapter("anthropic", http)
    assert isinstance(anth, AnthropicAdapter)
    messages = [*MSGS, ChatMessage("user", "otra"), ChatMessage("assistant", "vale")]
    out = anth.complete(ProviderRequest("m", messages, max_tokens=30))
    assert (out.text, out.input_tokens, out.output_tokens) == ("hola", 12, 4)
    call = http.calls[-1]
    assert call.headers == {"x-api-key": "clave-prueba", "anthropic-version": "2023-06-01"}
    assert call.body == {
        "model": "m",
        "max_tokens": 30,
        "system": "sé breve",
        "messages": [
            {"role": "user", "content": "hola\n\notra"},
            {"role": "assistant", "content": "vale"},
        ],
    }
    assert [m.name for m in anth.list_models()] == ["Modelo M"]


def test_gemini_format_discovery_and_pagination(http: SimulatedHttp_SOLO_PRUEBAS) -> None:
    http.on(
        "GET",
        f"{GEMINI}/models?pageSize=1000",
        reply(
            200,
            {
                "models": [
                    {
                        "name": "models/g-1",
                        "displayName": "G 1",
                        "inputTokenLimit": 1048576,
                        "outputTokenLimit": 8192,
                        "supportedGenerationMethods": ["generateContent"],
                    }
                ],
                "nextPageToken": "p2",
            },
        ),
    )
    http.on(
        "GET",
        f"{GEMINI}/models?pageSize=1000&pageToken=p2",
        reply(
            200,
            {"models": [{"name": "models/emb", "supportedGenerationMethods": ["embedContent"]}]},
        ),
    )
    http.on(
        "POST",
        f"{GEMINI}/models/g-1:generateContent",
        reply(
            200,
            {
                "candidates": [{"content": {"parts": [{"text": "hola"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 2},
            },
        ),
    )
    gem = adapter("gemini", http)
    assert isinstance(gem, GeminiAdapter)
    g1, emb = gem.list_models()
    assert (g1.model_id, g1.context_window, g1.max_output_tokens) == ("g-1", 1048576, 8192)
    assert g1.usable_for_chat
    assert not emb.usable_for_chat
    out = gem.complete(ProviderRequest("g-1", MSGS, max_tokens=40, json_mode=True))
    assert (out.text, out.input_tokens, out.output_tokens) == ("hola", 5, 2)
    call = http.calls[-1]
    assert call.headers == {"x-goog-api-key": "clave-prueba"}
    assert call.body == {
        "contents": [{"role": "user", "parts": [{"text": "hola"}]}],
        "generationConfig": {"maxOutputTokens": 40, "responseMimeType": "application/json"},
        "systemInstruction": {"parts": [{"text": "sé breve"}]},
    }
    http.on(
        "POST",
        f"{GEMINI}/models/g-1:generateContent",
        reply(200, {"promptFeedback": {"blockReason": "SAFETY"}}),
    )
    with pytest.raises(ProviderError) as err:
        gem.complete(ProviderRequest("g-1", MSGS))
    assert err.value.kind is ErrorKind.INCOMPATIBLE_RESPONSE
    assert "SAFETY" in str(err.value)


def test_ollama_local_format_context_and_health(http: SimulatedHttp_SOLO_PRUEBAS) -> None:
    http.on(
        "GET",
        f"{OLLAMA}/api/tags",
        reply(200, {"models": [{"name": "modelo:1b", "details": {"parameter_size": "1B"}}]}),
    )
    http.on("POST", f"{OLLAMA}/api/show", reply(200, {"model_info": {"x.context_length": 4096}}))
    http.on(
        "POST",
        f"{OLLAMA}/api/chat",
        reply(
            200,
            {
                "message": {"role": "assistant", "content": "hola"},
                "done_reason": "stop",
                "prompt_eval_count": 8,
                "eval_count": 2,
            },
        ),
    )
    http.on("GET", f"{OLLAMA}/api/version", reply(200, {"version": "0.5.0"}))
    oll = adapter("ollama", http)
    assert isinstance(oll, OllamaAdapter)
    (model,) = oll.list_models()
    assert (model.model_id, model.context_window, model.name) == (
        "modelo:1b",
        4096,
        "modelo:1b (1B)",
    )
    out = oll.complete(ProviderRequest("modelo:1b", MSGS, max_tokens=10))
    assert (out.text, out.input_tokens, out.output_tokens) == ("hola", 8, 2)
    assert http.calls[-1].headers == {}  # local: sin credenciales
    assert http.calls[-1].body["options"] == {"num_predict": 10}  # type: ignore[index]
    assert oll.health().ok


@pytest.mark.parametrize(
    ("status", "body", "headers", "kind", "retry"),
    [
        (
            429,
            {"error": {"message": "Rate limit reached"}},
            {"retry-after": "7"},
            ErrorKind.RATE_LIMIT,
            7.0,
        ),
        (
            429,
            {"error": {"code": "insufficient_quota", "message": "exceeded quota"}},
            {},
            ErrorKind.QUOTA_EXHAUSTED,
            None,
        ),
        (402, {"error": {"message": "Insufficient credits"}}, {}, ErrorKind.QUOTA_EXHAUSTED, None),
        (401, {"error": {"message": "invalid api key"}}, {}, ErrorKind.AUTH, None),
        (
            400,
            {"error": {"status": "INVALID_ARGUMENT", "message": "API key not valid"}},
            {},
            ErrorKind.AUTH,
            None,
        ),
        (404, {"error": {"code": "model_not_found"}}, {}, ErrorKind.MODEL_NOT_FOUND, None),
        (400, {"error": {"code": "context_length_exceeded"}}, {}, ErrorKind.CONTEXT_TOO_LONG, None),
        (503, {"error": {"message": "unavailable"}}, {}, ErrorKind.PROVIDER_DOWN, None),
        (529, {"error": {"type": "overloaded_error"}}, {}, ErrorKind.TEMPORARY, None),
        (500, {"error": {"message": "oops"}}, {}, ErrorKind.TEMPORARY, None),
        (400, {"error": {"message": "bad param"}}, {}, ErrorKind.BAD_REQUEST, None),
    ],
)
def test_error_classification(
    http: SimulatedHttp_SOLO_PRUEBAS,
    status: int,
    body: dict[str, object],
    headers: dict[str, str],
    kind: ErrorKind,
    retry: float | None,
) -> None:
    http.on("POST", f"{GROQ}/chat/completions", reply(status, body, headers))
    groq = adapter("groq", http)
    assert isinstance(groq, OpenAICompatibleAdapter)
    with pytest.raises(ProviderError) as err:
        groq.complete(ProviderRequest("m", MSGS))
    assert err.value.kind is kind
    assert err.value.retry_after_s == retry
    assert err.value.provider == "groq"


@pytest.mark.parametrize(
    ("failure", "kind"),
    [
        (TransportError("timeout", "Sin respuesta"), ErrorKind.TIMEOUT),
        (TransportError("connection", "refused"), ErrorKind.PROVIDER_DOWN),
    ],
)
def test_transport_failures(
    http: SimulatedHttp_SOLO_PRUEBAS, failure: TransportError, kind: ErrorKind
) -> None:
    http.on("POST", f"{GROQ}/chat/completions", failure)
    groq = adapter("groq", http)
    assert isinstance(groq, OpenAICompatibleAdapter)
    with pytest.raises(ProviderError) as err:
        groq.complete(ProviderRequest("m", MSGS))
    assert err.value.kind is kind
    health = groq.health()
    assert not health.ok


def test_incompatible_responses(http: SimulatedHttp_SOLO_PRUEBAS) -> None:
    from stanley.router.transport import HttpResult

    groq = adapter("groq", http)
    assert isinstance(groq, OpenAICompatibleAdapter)
    for bad in (
        HttpResult(200, {}, b"<html>", 1.0),
        reply(200, {"choices": []}),
        reply(200, {"choices": [{"message": {"content": None}}]}),
        reply(200, [1]),
    ):
        http.on("POST", f"{GROQ}/chat/completions", bad)
        with pytest.raises(ProviderError) as err:
            groq.complete(ProviderRequest("m", MSGS))
        assert err.value.kind is ErrorKind.INCOMPATIBLE_RESPONSE


def test_missing_key_is_not_configured(http: SimulatedHttp_SOLO_PRUEBAS) -> None:
    groq = OpenAICompatibleAdapter("groq", default_config().providers["groq"], None, http)
    with pytest.raises(ProviderError) as err:
        groq.complete(ProviderRequest("m", MSGS))
    assert err.value.kind is ErrorKind.NOT_CONFIGURED
    assert http.calls == []


def test_embeddings_endpoints(http: SimulatedHttp_SOLO_PRUEBAS) -> None:
    http.on(
        "POST",
        f"{GROQ}/embeddings",
        reply(
            200,
            {
                "data": [
                    {"index": 1, "embedding": [0.3, 0.4]},
                    {"index": 0, "embedding": [0.1, 0.2]},
                ],
                "usage": {"prompt_tokens": 5},
            },
        ),
    )
    groq = adapter("groq", http)
    assert isinstance(groq, OpenAICompatibleAdapter)
    assert groq.embed("e", ["a", "b"]) == ([[0.1, 0.2], [0.3, 0.4]], 5)
    assert http.calls[-1].body == {"model": "e", "input": ["a", "b"]}
    http.on(
        "POST",
        f"{GEMINI}/models/emb:batchEmbedContents",
        reply(200, {"embeddings": [{"values": [1, 2]}]}),
    )
    gem = adapter("gemini", http)
    assert isinstance(gem, GeminiAdapter)
    assert gem.embed("emb", ["hola"]) == ([[1.0, 2.0]], None)
    assert http.calls[-1].body == {
        "requests": [{"model": "models/emb", "content": {"parts": [{"text": "hola"}]}}]
    }
    anth = adapter("anthropic", http)
    assert isinstance(anth, AnthropicAdapter)
    with pytest.raises(ProviderError, match="no ofrece"):
        anth.embed("m", ["x"])
    http.on("POST", f"{GROQ}/embeddings", reply(200, {"data": [{"embedding": "no"}]}))
    with pytest.raises(ProviderError) as err:
        groq.embed("e", ["a"])
    assert err.value.kind is ErrorKind.INCOMPATIBLE_RESPONSE
