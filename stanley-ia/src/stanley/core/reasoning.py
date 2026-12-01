"""Reasoning Coordinator: interfaz con proveedores de modelos de IA.

* :class:`ModelProvider` es el contrato que implementará cada proveedor real (y el futuro
  STANLEY MODEL ROUTER, que elegirá automáticamente; aquí NO se implementa la selección).
* En esta versión **no hay ningún proveedor conectado**: STANLEY no tiene claves configuradas y
  no se inventan modelos ni conexiones. CORE funciona con reglas deterministas y lo declara.
* Un modelo solo devuelve TEXTO. Nunca recibe herramientas ni puede ejecutar nada: si propone una
  acción, CORE la valida con su lista cerrada de intenciones y la ejecuta (si procede) mediante
  el Tool Manager, con permisos y aprobaciones.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from stanley.core.models import Capability


@dataclass(frozen=True)
class ModelRequest:
    capability: Capability
    prompt: str
    system: str = ""
    max_tokens: int = 512


@dataclass(frozen=True)
class ModelResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


@runtime_checkable
class ModelProvider(Protocol):
    name: str
    capabilities: frozenset[Capability]

    def complete(self, request: ModelRequest) -> ModelResponse: ...


class ReasoningCoordinator:
    """Encamina peticiones de capacidad a proveedores registrados, con presupuesto de llamadas."""

    def __init__(self, providers: Iterable[ModelProvider] = (), *, max_calls: int = 20) -> None:
        self._providers: list[ModelProvider] = []
        self.max_calls = max_calls
        self.calls = 0
        for provider in providers:
            self.register(provider)

    def register(self, provider: ModelProvider) -> None:
        if not isinstance(provider, ModelProvider):
            raise TypeError("El proveedor no cumple el contrato ModelProvider")
        self._providers.append(provider)

    def providers(self) -> list[dict[str, object]]:
        return [
            {"name": p.name, "capabilities": sorted(c.value for c in p.capabilities)}
            for p in self._providers
        ]

    def available(self, capability: Capability) -> list[str]:
        return [p.name for p in self._providers if capability in p.capabilities]

    def request(self, request: ModelRequest) -> ModelResponse | None:
        """Devuelve ``None`` si no hay proveedor para la capacidad o se agotó el presupuesto."""
        if self.calls >= self.max_calls:
            return None
        provider = next((p for p in self._providers if request.capability in p.capabilities), None)
        if provider is None:
            return None
        self.calls += 1
        return provider.complete(request)
