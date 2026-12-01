"""Reasoning Coordinator: interfaz con proveedores de modelos de IA.

* :class:`ModelProvider` es el contrato de un proveedor. Desde el Bloque 8 lo implementa
  STANLEY MODEL ROUTER (``stanley.router.core_bridge``), que elige el modelo, aplica fallback,
  presupuesto y límites. CORE puede pedir estrategia (recomendado, específico, económico, rápido,
  mayor capacidad, multimodelo).
* El router solo ofrece las capacidades de los modelos realmente utilizables (proveedor
  habilitado, con clave y sano). Si no hay ninguno, CORE funciona con reglas deterministas y lo
  declara; si el router falla, :meth:`ReasoningCoordinator.request` devuelve ``None`` y CORE
  sigue con reglas (nunca se inventa una respuesta).
* Un modelo solo devuelve TEXTO. Nunca recibe herramientas ni puede ejecutar nada: si propone una
  acción, CORE la valida con su lista cerrada de intenciones y la ejecuta (si procede) mediante
  el Tool Manager, con permisos y aprobaciones.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from stanley.core.models import Capability


@dataclass(frozen=True)
class ModelRequest:
    capability: Capability
    prompt: str
    system: str = ""
    max_tokens: int = 512
    # Bloque 8 (aditivo): estrategia del Model Router y modelo concreto (proveedor/id)
    strategy: str = "recommended"
    model: str | None = None
    important: bool = False


@dataclass(frozen=True)
class ModelResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    # Bloque 8 (aditivo): motivo de selección, costo, presupuesto, cambios de modelo, errores
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class ModelProvider(Protocol):
    name: str

    @property
    def capabilities(self) -> frozenset[Capability]: ...

    def complete(self, request: ModelRequest) -> ModelResponse: ...


class ReasoningCoordinator:
    """Encamina peticiones de capacidad a proveedores registrados, con presupuesto de llamadas."""

    def __init__(self, providers: Iterable[ModelProvider] = (), *, max_calls: int = 20) -> None:
        self._providers: list[ModelProvider] = []
        self.max_calls = max_calls
        self.calls = 0
        self.last_error = ""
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
        try:
            return provider.complete(request)
        except Exception as exc:  # el proveedor falló: CORE sigue con reglas, sin inventar
            self.last_error = f"{provider.name}: {exc}"[:300]
            logging.getLogger("stanley.core").warning("Proveedor de modelos: %s", self.last_error)
            return None
