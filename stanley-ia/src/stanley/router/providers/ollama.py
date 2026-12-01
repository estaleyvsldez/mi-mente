"""Adaptador para Ollama (modelos locales): ``/api/chat``, ``/api/tags``, ``/api/show``.

No necesita clave ni envía datos fuera del equipo. El contexto máximo se lee de
``/api/show`` (``model_info.<arquitectura>.context_length``), que informa el propio modelo.
"""

from __future__ import annotations

import time
from typing import Any

from stanley.router.models import ProviderError, ProviderRequest, ProviderResponse
from stanley.router.providers.base import DiscoveredModel, HealthResult, HttpAdapter, int_or_none


class OllamaAdapter(HttpAdapter):
    auth_required = False

    def _context_length(self, name: str) -> int | None:
        try:
            data = self._json(self._send("POST", "/api/show", body={"model": name}, timeout_s=10))
        except ProviderError:
            return None
        info = data.get("model_info")
        if not isinstance(info, dict):
            return None
        for key, value in info.items():
            if str(key).endswith(".context_length"):
                return int_or_none(value)
        return None

    def list_models(self) -> list[DiscoveredModel]:
        data = self._json(self._send("GET", "/api/tags", timeout_s=10))
        items = data.get("models")
        if not isinstance(items, list):
            raise self.incompatible("El listado de modelos no tiene el campo 'models'")
        found = []
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                details = item.get("details") or {}
                size = details.get("parameter_size", "") if isinstance(details, dict) else ""
                found.append(
                    DiscoveredModel(
                        model_id=item["name"],
                        name=f"{item['name']} ({size})" if size else item["name"],
                        context_window=self._context_length(item["name"]),
                        input_modalities=["text"],
                        output_modalities=["text"],
                    )
                )
        return found

    def health(self) -> HealthResult:
        start = time.perf_counter()
        try:
            data = self._json(self._send("GET", "/api/version", timeout_s=5))
        except ProviderError as exc:
            return HealthResult(False, (time.perf_counter() - start) * 1000, str(exc), exc)
        version = data.get("version", "?")
        return HealthResult(True, (time.perf_counter() - start) * 1000, f"Ollama {version}")

    def embed(self, model_id: str, texts: list[str]) -> tuple[list[list[float]], int | None]:
        """``POST /api/embed`` (Ollama, local)."""
        body = {"model": model_id, "input": texts}
        data = self._json(self._send("POST", "/api/embed", body=body, model=model_id), model_id)
        tokens = int_or_none(data.get("prompt_eval_count"))
        return self.vectors(data.get("embeddings"), model_id), tokens

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        options: dict[str, Any] = {"num_predict": request.max_tokens}
        if request.temperature is not None:
            options["temperature"] = request.temperature
        body: dict[str, Any] = {
            "model": request.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "stream": False,
            "options": options,
        }
        if request.json_mode:
            body["format"] = "json"
        start = time.perf_counter()
        data = self._json(self._send("POST", "/api/chat", body=body, model=request.model_id))
        message = data.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise self.incompatible("La respuesta no contiene 'message.content'", request.model_id)
        return ProviderResponse(
            text=message["content"],
            model_id=str(data.get("model") or request.model_id),
            input_tokens=int_or_none(data.get("prompt_eval_count")),
            output_tokens=int_or_none(data.get("eval_count")),
            finish_reason=str(data.get("done_reason") or ""),
            latency_ms=(time.perf_counter() - start) * 1000,
        )
