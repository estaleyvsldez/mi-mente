"""API de STANLEY MODEL ROUTER (``/api/v1/router``).

Estado, proveedores, modelos (registro y descubrimiento real), salud, consumo, presupuesto,
configuración y la petición a modelos (``POST /complete``). Ninguna respuesta incluye claves de
API: solo si están configuradas y el nombre de su variable de entorno.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Query, Request, Response
from pydantic import Field, ValidationError

from stanley.backend.api.deps import State, acting
from stanley.backend.api.responses import ok
from stanley.backend.errors import BackendError, DomainValidationError, NotFoundError
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.router import ModelRouter, RouteRequest
from stanley.router.costs import BudgetApprovalForbidden

router = APIRouter(prefix="/router", tags=["model_router"])
ProviderName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{1,31}$")]


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


class ProviderSelector(InputModel):
    provider: ProviderName | None = None


class BudgetApproval(InputModel):
    approved_by: Annotated[str, Field(min_length=1, max_length=100)]
    extra_usd: Annotated[float, Field(gt=0, le=100)]
    period: Literal["day", "month"] = "day"


def _router(state: State) -> ModelRouter:
    module = state.modules.get("model_router")
    assert isinstance(module, ModelRouter)  # noqa: S101 - registrado al crear la app
    return module


def _known(rt: ModelRouter, provider: str | None) -> None:
    if provider is not None and provider not in rt.providers.names():
        raise NotFoundError(f"Proveedor desconocido: {provider}")


@router.get("/status", summary="Estado del router: proveedores, modelos utilizables, presupuesto")
def status(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _router(state).status())


@router.get("/providers", summary="Proveedores compatibles y su configuración (sin claves)")
def providers(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    rt = _router(state)
    health = rt.health.snapshot()
    data = [
        {**p, "health": health.get(p["name"], {"status": "unknown"})}
        for p in rt.providers.describe()
    ]
    return ok(request, data)


@router.get("/models", summary="Model Registry")
def models(
    request: Request,
    state: State,
    provider: Annotated[str | None, Query(max_length=32)] = None,
    eligible: bool = False,
) -> ApiResponse[list[dict[str, Any]]]:
    rt = _router(state)
    items = rt.eligible_models() if eligible else rt.registry.all()
    data = [m.model_dump(mode="json") for m in items if provider in (None, m.provider)]
    return ok(request, data)


@router.get("/models/{key:path}", summary="Un modelo del registro (proveedor/id)")
def model(key: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    info = _router(state).registry.get(key)
    if info is None:
        raise NotFoundError(f"Modelo no registrado: {key}")
    return ok(request, info.model_dump(mode="json"))


@router.post("/models/refresh", summary="Descubrir modelos (listado oficial del proveedor)")
def refresh(body: ProviderSelector, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    rt = _router(state)
    _known(rt, body.provider)
    return ok(request, rt.refresh(body.provider))


@router.get("/health", summary="Health Monitor: estado de cada proveedor")
def health(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    rt = _router(state)
    return ok(request, {"providers": rt.health.snapshot(), "cooldowns": rt.ratelimit.status()})


@router.post("/health/check", summary="Comprobación activa sin consumir tokens")
def health_check(
    body: ProviderSelector, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    rt = _router(state)
    _known(rt, body.provider)
    return ok(request, rt.check_health(body.provider))


@router.get("/health/history", summary="Historial de disponibilidad y fallos")
def health_history(
    request: Request,
    state: State,
    provider: Annotated[str | None, Query(max_length=32)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _router(state).health.history(provider, limit))


@router.get("/usage", summary="Consumo de tokens y costos por proveedor y modelo")
def usage(
    request: Request,
    state: State,
    day: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    month: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")] = None,
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _router(state).usage.summary(day=day, month=month))


@router.get("/usage/history", summary="Historial de llamadas (sin contenido)")
def usage_history(
    request: Request, state: State, limit: Annotated[int, Query(ge=1, le=500)] = 50
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _router(state).usage.history(limit))


@router.get("/budget", summary="Presupuesto: gastado, límites y restante")
def budget(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _router(state).costs.status())


@router.post("/budget/approve", summary="Ampliar el presupuesto del periodo (solo una persona)")
def budget_approve(
    body: BudgetApproval, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    rt = _router(state)
    approver = acting(request, body.approved_by)
    try:
        data = rt.costs.approve_extra(
            approved_by=approver, extra_usd=body.extra_usd, period=body.period
        )
    except BudgetApprovalForbidden as exc:
        raise ForbiddenError(str(exc)) from exc
    rt.audit.append("router.budget.approve", approver, data)
    return ok(request, data)


@router.get("/config", summary="Configuración del router (sin claves)")
def get_config(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _router(state).config_manager.config.model_dump(mode="json"))


@router.put("/config", summary="Sustituir la configuración (validada; no admite claves)")
def put_config(
    request: Request, state: State, body: Annotated[dict[str, Any], Body()]
) -> ApiResponse[dict[str, Any]]:
    rt = _router(state)
    try:
        config = rt.config_manager.update(body)
    except ValidationError as exc:
        errors = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
        raise DomainValidationError("; ".join(errors)[:1000]) from exc
    except ValueError as exc:
        raise DomainValidationError(str(exc)) from exc
    rt.audit.append(
        "router.config.update",
        "user",
        {"providers_enabled": [n for n, p in config.providers.items() if p.enabled]},
    )
    return ok(request, config.model_dump(mode="json"))


@router.post("/complete", summary="Enviar una petición a los modelos (enrutamiento y fallback)")
def complete(
    body: RouteRequest, request: Request, response: Response, state: State
) -> ApiResponse[dict[str, Any]]:
    result = _router(state).route(body)
    response.status_code = {"completed": 200, "needs_approval": 202, "rejected": 413}.get(
        result["status"], 503
    )
    return ok(request, result)
