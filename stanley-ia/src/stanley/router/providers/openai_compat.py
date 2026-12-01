"""Adaptador para APIs compatibles con OpenAI Chat Completions.

Cubre OpenAI, DeepSeek, Groq y OpenRouter (todos documentan ``POST /chat/completions`` y
``GET /models`` con autenticación ``Authorization: Bearer``) y cualquier otro servicio que
publique esa misma interfaz.

Datos reales que se aprovechan del listado de modelos cuando el proveedor los informa:
``context_window`` (Groq), ``context_length``, ``pricing`` (USD por token),
``architecture.input_modalities``/``output_modalities`` y ``supported_parameters`` (OpenRouter).
"""

from __future__ import annotations

import time
from typing import Any

from stanley.router.models import ProviderRequest, ProviderResponse
from stanley.router.providers.base import DiscoveredModel, HttpAdapter, int_or_none

_RATE_HEADERS = (
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
    "retry-after",
)


def _per_mtok(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number * 1_000_000, 6) if number >= 0 else None


def _discovered(item: dict[str, Any]) -> DiscoveredModel | None:
    model_id = item.get("id")
    if not isinstance(model_id, str) or not model_id:
        return None
    arch = item.get("architecture") if isinstance(item.get("architecture"), dict) else {}
    pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
    params = item.get("supported_parameters")
    caps: list[str] = []
    if isinstance(params, list):
        if "tools" in params:
            caps.append("tools")
        if "response_format" in params or "structured_outputs" in params:
            caps.append("json")
        if "reasoning" in params or "include_reasoning" in params:
            caps.append("reasoning")
    inputs = [str(m) for m in arch.get("input_modalities", [])] if arch else []
    if "image" in inputs:
        caps.append("vision")
    top = item.get("top_provider") if isinstance(item.get("top_provider"), dict) else {}
    return DiscoveredModel(
        model_id=model_id,
        name=str(item.get("name") or model_id),
        context_window=int_or_none(item.get("context_window") or item.get("context_length")),
        max_output_tokens=int_or_none(top.get("max_completion_tokens")) if top else None,
        input_modalities=inputs,
        output_modalities=[str(m) for m in arch.get("output_modalities", [])] if arch else [],
        capabilities=caps,
        input_per_mtok=_per_mtok(pricing.get("prompt")) if pricing else None,
        output_per_mtok=_per_mtok(pricing.get("completion")) if pricing else None,
        usable_for_chat=item.get("active", True) is not False,
    )


class OpenAICompatibleAdapter(HttpAdapter):
    def embed(self, model_id: str, texts: list[str]) -> tuple[list[list[float]], int | None]:
        """``POST /embeddings`` (OpenAI y servicios compatibles)."""
        body = {"model": model_id, "input": texts}
        data = self._json(self._send("POST", "/embeddings", body=body, model=model_id), model_id)
        items = data.get("data")
        if not isinstance(items, list):
            raise self.incompatible("La respuesta no contiene 'data'", model_id)
        ordered = sorted(
            (i for i in items if isinstance(i, dict)), key=lambda i: int(i.get("index", 0))
        )
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        tokens = int_or_none(usage.get("prompt_tokens")) if usage else None
        return self.vectors([i.get("embedding") for i in ordered], model_id), tokens

    def list_models(self) -> list[DiscoveredModel]:
        data = self._json(self._send("GET", "/models", timeout_s=30))
        items = data.get("data")
        if not isinstance(items, list):
            raise self.incompatible("El listado de modelos no tiene el campo 'data'")
        found = [_discovered(i) for i in items if isinstance(i, dict)]
        return [m for m in found if m is not None]

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        body: dict[str, Any] = {
            "model": request.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            self.config.max_tokens_field: request.max_tokens,
        }
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.json_mode:
            body["response_format"] = {"type": "json_object"}
        start = time.perf_counter()
        result = self._send("POST", "/chat/completions", body=body, model=request.model_id)
        data = self._json(result, request.model_id)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise self.incompatible("La respuesta no contiene 'choices'", request.model_id)
        message = choices[0].get("message") or {}
        text = message.get("content") if isinstance(message, dict) else None
        if not isinstance(text, str):
            raise self.incompatible("La respuesta no contiene texto", request.model_id)
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        cost = usage.get("cost") if usage else None
        return ProviderResponse(
            text=text,
            model_id=str(data.get("model") or request.model_id),
            input_tokens=int_or_none(usage.get("prompt_tokens")) if usage else None,
            output_tokens=int_or_none(usage.get("completion_tokens")) if usage else None,
            finish_reason=str(choices[0].get("finish_reason") or ""),
            latency_ms=(time.perf_counter() - start) * 1000,
            reported_cost_usd=float(cost) if isinstance(cost, int | float) else None,
            rate_limit={k: result.headers[k] for k in _RATE_HEADERS if k in result.headers},
        )
