"""Adaptador para la API Messages de Anthropic (``POST /v1/messages``, ``GET /v1/models``).

Autenticación con la cabecera ``x-api-key`` y versión ``anthropic-version: 2023-06-01``. Los
mensajes ``system`` van en el campo ``system``; los turnos deben alternar usuario/asistente y
empezar por el usuario (se fusionan turnos consecutivos del mismo rol).
"""

from __future__ import annotations

import time
from typing import Any

from stanley.router.models import ChatMessage, ProviderRequest, ProviderResponse
from stanley.router.providers.base import DiscoveredModel, HttpAdapter, int_or_none

API_VERSION = "2023-06-01"
_RATE_HEADERS = (
    "anthropic-ratelimit-requests-limit",
    "anthropic-ratelimit-requests-remaining",
    "anthropic-ratelimit-requests-reset",
    "anthropic-ratelimit-tokens-remaining",
    "retry-after",
)


def to_anthropic(messages: list[ChatMessage]) -> tuple[str, list[dict[str, str]]]:
    system = "\n\n".join(m.content for m in messages if m.role == "system")
    turns: list[dict[str, str]] = []
    for message in messages:
        if message.role == "system":
            continue
        if turns and turns[-1]["role"] == message.role:
            turns[-1]["content"] += "\n\n" + message.content
        else:
            turns.append({"role": message.role, "content": message.content})
    if not turns or turns[0]["role"] != "user":
        turns.insert(0, {"role": "user", "content": "(continúa)"})
    return system, turns


class AnthropicAdapter(HttpAdapter):
    def _auth_headers(self, secret: str) -> dict[str, str]:
        return {"x-api-key": secret, "anthropic-version": API_VERSION}

    def list_models(self) -> list[DiscoveredModel]:
        data = self._json(self._send("GET", "/models?limit=1000", timeout_s=30))
        items = data.get("data")
        if not isinstance(items, list):
            raise self.incompatible("El listado de modelos no tiene el campo 'data'")
        return [
            DiscoveredModel(model_id=str(i["id"]), name=str(i.get("display_name") or i["id"]))
            for i in items
            if isinstance(i, dict) and isinstance(i.get("id"), str)
        ]

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        system, turns = to_anthropic(request.messages)
        body: dict[str, Any] = {
            "model": request.model_id,
            "max_tokens": request.max_tokens,
            "messages": turns,
        }
        if system:
            body["system"] = system
        if request.temperature is not None:
            body["temperature"] = request.temperature
        start = time.perf_counter()
        result = self._send("POST", "/messages", body=body, model=request.model_id)
        data = self._json(result, request.model_id)
        blocks = data.get("content")
        if not isinstance(blocks, list):
            raise self.incompatible("La respuesta no contiene 'content'", request.model_id)
        text = "".join(
            str(b.get("text", ""))
            for b in blocks
            if isinstance(b, dict) and b.get("type") == "text"
        )
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return ProviderResponse(
            text=text,
            model_id=str(data.get("model") or request.model_id),
            input_tokens=int_or_none(usage.get("input_tokens")) if usage else None,
            output_tokens=int_or_none(usage.get("output_tokens")) if usage else None,
            finish_reason=str(data.get("stop_reason") or ""),
            latency_ms=(time.perf_counter() - start) * 1000,
            rate_limit={k: result.headers[k] for k in _RATE_HEADERS if k in result.headers},
        )
