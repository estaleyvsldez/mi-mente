"""Integración con STANLEY CORE: el router como ``ModelProvider`` del Reasoning Coordinator.

CORE pide una capacidad y, opcionalmente, una estrategia (``recommended``, ``specific``,
``cheapest``, ``fastest``, ``most_capable``, ``multi``) o un modelo concreto. El router devuelve
el texto y, en ``metadata``, el modelo y proveedor elegidos, el motivo, el estado, el costo, el
presupuesto disponible, los cambios de modelo y los errores.

``capabilities`` es **dinámico**: solo incluye las capacidades declaradas o medidas de los
modelos utilizables en este momento. Sin modelos utilizables está vacío y CORE usa sus reglas.
"""

from __future__ import annotations

from stanley.core.models import Capability
from stanley.core.reasoning import ModelRequest, ModelResponse
from stanley.router.engine import ModelRouter, RouteRequest, RouterError

_CORE_CAPS = {c.value: c for c in Capability}


class RouterModelProvider:
    name = "model_router"

    def __init__(self, router: ModelRouter) -> None:
        self.router = router

    @property
    def capabilities(self) -> frozenset[Capability]:
        return frozenset(_CORE_CAPS[c] for c in self.router.capabilities() if c in _CORE_CAPS)

    def complete(self, request: ModelRequest) -> ModelResponse:
        result = self.router.route(
            RouteRequest(
                task_type=request.capability.value,
                strategy=request.strategy,  # type: ignore[arg-type]
                model=request.model,
                prompt=request.prompt,
                system=request.system,
                max_tokens=max(request.max_tokens, 16),
                important=request.important,
                actor="core",
                origin="core",
            )
        )
        if result["status"] != "completed":
            raise RouterError(result["message"], result)
        metadata = {
            k: result[k]
            for k in ("request_id", "reason", "status", "cost", "budget", "switches", "errors")
        }
        return ModelResponse(
            text=result["result"],
            provider=f"{self.name}:{result['provider']}",
            model=result["model"],
            input_tokens=result["usage"]["input_tokens"],
            output_tokens=result["usage"]["output_tokens"],
            metadata=metadata,
        )
