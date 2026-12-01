"""Adaptador para la API Gemini (Google AI): ``models/{id}:generateContent`` y ``GET /models``.

Autenticación con la cabecera ``x-goog-api-key``. El listado informa de verdad
``inputTokenLimit``, ``outputTokenLimit`` y ``supportedGenerationMethods``.
"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

from stanley.router.models import ProviderRequest, ProviderResponse
from stanley.router.providers.base import DiscoveredModel, HttpAdapter, int_or_none


class GeminiAdapter(HttpAdapter):
    def _auth_headers(self, secret: str) -> dict[str, str]:
        return {"x-goog-api-key": secret}

    def list_models(self) -> list[DiscoveredModel]:
        found: list[DiscoveredModel] = []
        token = ""
        for _ in range(5):  # como máximo 5 páginas
            path = "/models?pageSize=1000" + (f"&pageToken={quote(token)}" if token else "")
            data = self._json(self._send("GET", path, timeout_s=30))
            items = data.get("models")
            if not isinstance(items, list):
                raise self.incompatible("El listado de modelos no tiene el campo 'models'")
            for item in items:
                if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                    continue
                methods = item.get("supportedGenerationMethods") or []
                found.append(
                    DiscoveredModel(
                        model_id=item["name"].removeprefix("models/"),
                        name=str(item.get("displayName") or item["name"]),
                        context_window=int_or_none(item.get("inputTokenLimit")),
                        max_output_tokens=int_or_none(item.get("outputTokenLimit")),
                        usable_for_chat="generateContent" in methods,
                    )
                )
            token = str(data.get("nextPageToken") or "")
            if not token:
                break
        return found

    def embed(self, model_id: str, texts: list[str]) -> tuple[list[list[float]], int | None]:
        """``POST models/{id}:batchEmbedContents`` (API Gemini)."""
        name = f"models/{model_id}"
        body = {"requests": [{"model": name, "content": {"parts": [{"text": t}]}} for t in texts]}
        path = f"/models/{quote(model_id, safe='-._')}:batchEmbedContents"
        data = self._json(self._send("POST", path, body=body, model=model_id), model_id)
        items = data.get("embeddings")
        if not isinstance(items, list):
            raise self.incompatible("La respuesta no contiene 'embeddings'", model_id)
        values = [i.get("values") if isinstance(i, dict) else None for i in items]
        return self.vectors(values, model_id), None

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        system = "\n\n".join(m.content for m in request.messages if m.role == "system")
        contents = [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in request.messages
            if m.role != "system"
        ]
        config: dict[str, Any] = {"maxOutputTokens": request.max_tokens}
        if request.temperature is not None:
            config["temperature"] = request.temperature
        if request.json_mode:
            config["responseMimeType"] = "application/json"
        body: dict[str, Any] = {"contents": contents, "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        start = time.perf_counter()
        path = f"/models/{quote(request.model_id, safe='-._')}:generateContent"
        data = self._json(self._send("POST", path, body=body, model=request.model_id))
        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            feedback = data.get("promptFeedback") or {}
            reason = feedback.get("blockReason", "sin candidatos") if feedback else "sin candidatos"
            raise self.incompatible(f"Gemini no devolvió respuesta ({reason})", request.model_id)
        first = candidates[0] if isinstance(candidates[0], dict) else {}
        parts = (first.get("content") or {}).get("parts") or []
        text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
        usage = data.get("usageMetadata") if isinstance(data.get("usageMetadata"), dict) else {}
        return ProviderResponse(
            text=text,
            model_id=str(data.get("modelVersion") or request.model_id),
            input_tokens=int_or_none(usage.get("promptTokenCount")) if usage else None,
            output_tokens=int_or_none(usage.get("candidatesTokenCount")) if usage else None,
            finish_reason=str(first.get("finishReason") or ""),
            latency_ms=(time.perf_counter() - start) * 1000,
        )
