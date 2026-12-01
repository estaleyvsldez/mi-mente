"""Transporte HTTP SIMULADO — SOLO PARA PRUEBAS.

Reproduce el formato documentado de las respuestas de cada proveedor para ejercitar el código
real de los adaptadores, el router y el fallback sin red ni credenciales. Nunca se usa fuera de
``tests/``; las conexiones reales solo se prueban con credenciales autorizadas.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from stanley.router.transport import HttpResult, TransportError

Handler = HttpResult | TransportError | Callable[[dict[str, Any] | None], HttpResult]


def reply(status: int, data: Any, headers: dict[str, str] | None = None) -> HttpResult:
    return HttpResult(status, headers or {}, json.dumps(data).encode(), 5.0)


def openai_chat(text: str, *, prompt: int = 11, completion: int = 7, **extra: Any) -> HttpResult:
    usage: dict[str, Any] = {"prompt_tokens": prompt, "completion_tokens": completion}
    usage.update(extra.pop("usage", {}))
    body = {
        "choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
        "usage": usage,
        **extra,
    }
    return reply(200, body)


@dataclass
class Call:
    method: str
    url: str
    headers: dict[str, str]
    body: dict[str, Any] | None


@dataclass
class SimulatedHttp_SOLO_PRUEBAS:  # noqa: N801 - el nombre deja claro que es simulado
    routes: dict[tuple[str, str], list[Handler]] = field(default_factory=dict)
    calls: list[Call] = field(default_factory=list)

    def on(self, method: str, url: str, *handlers: Handler) -> None:
        self.routes[(method, url)] = list(handlers)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        body: dict[str, Any] | None = None,
        timeout_s: float,
    ) -> HttpResult:
        self.calls.append(Call(method, url, headers, body))
        handlers = self.routes.get((method, url))
        if handlers is None:
            raise TransportError("connection", f"Sin ruta simulada para {method} {url}")
        handler = handlers.pop(0) if len(handlers) > 1 else handlers[0]
        if isinstance(handler, TransportError):
            raise handler
        if isinstance(handler, HttpResult):
            return handler
        return handler(body)

    def to(self, url_part: str) -> list[Call]:
        return [c for c in self.calls if url_part in c.url]
