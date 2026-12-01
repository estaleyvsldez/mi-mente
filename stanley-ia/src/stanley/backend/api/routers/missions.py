"""API del Mission Engine y de los agentes (``/api/v1/missions``, ``/api/v1/agents``).

Quién actúa: cabecera ``X-Stanley-Actor`` (por defecto ``user``). Solo una persona puede
autorizar o rechazar acciones de nivel 2 y 3 (403 para ``ai``, ``core`` o agentes).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import Field

from stanley.backend.api.deps import State
from stanley.backend.api.responses import ok
from stanley.backend.errors import (
    BackendError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.missions import ApprovalForbidden, MissionEngine, MissionError, MissionNotFound
from stanley.missions.models import MissionCreate

router = APIRouter(tags=["misiones y agentes"])
Actor = Annotated[str, Header(alias="X-Stanley-Actor", min_length=1, max_length=100)]


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


class Decision(InputModel):
    confirmation: str = Field(default="", max_length=100)
    reason: str = Field(default="", max_length=300)


class AgentUpdate(InputModel):
    enabled: bool | None = None
    model_key: str | None = Field(default=None, max_length=250)
    model_strategy: (
        Literal["recommended", "cheapest", "fastest", "most_capable", "multi"] | None
    ) = None
    clear_model: bool = False


def _engine(state: State) -> MissionEngine:
    engine = state.modules.get("mission_engine")
    assert isinstance(engine, MissionEngine)  # noqa: S101 - registrado al crear la app
    return engine


def _call(function: Any, *args: Any, validation: bool = False, **kwargs: Any) -> Any:
    try:
        return function(*args, **kwargs)
    except ApprovalForbidden as exc:
        raise ForbiddenError(str(exc)) from exc
    except MissionNotFound as exc:
        raise NotFoundError(str(exc)) from exc
    except MissionError as exc:
        raise (DomainValidationError if validation else ConflictError)(str(exc)) from exc


@router.post("/missions", status_code=201, summary="Crear una misión (planifica y la inicia)")
def create_mission(
    body: MissionCreate, request: Request, state: State, actor: Actor = "user"
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).create, body, actor=actor, validation=True))


@router.post("/missions/plan", summary="Ver el plan de una misión sin crearla")
def plan_mission(
    body: MissionCreate, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).preview, body, validation=True))


@router.get("/missions", summary="Listar misiones")
def list_missions(
    request: Request,
    state: State,
    status: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).list_missions(status=status, limit=limit))


@router.get("/missions/monitor", summary="Mission Monitor: estado global")
def monitor(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _engine(state).monitor())


@router.get("/missions/approvals", summary="Autorizaciones pendientes (niveles 2 y 3)")
def approvals(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).pending_approvals())


@router.post("/missions/approvals/{approval_id}/approve", summary="Autorizar (solo una persona)")
def approve(
    approval_id: str, body: Decision, request: Request, state: State, actor: Actor = "user"
) -> ApiResponse[dict[str, Any]]:
    return ok(
        request,
        _call(
            _engine(state).decide,
            approval_id,
            actor=actor,
            approve=True,
            confirmation=body.confirmation,
            reason=body.reason,
        ),
    )


@router.post("/missions/approvals/{approval_id}/reject", summary="Rechazar (solo una persona)")
def reject(
    approval_id: str, body: Decision, request: Request, state: State, actor: Actor = "user"
) -> ApiResponse[dict[str, Any]]:
    return ok(
        request,
        _call(_engine(state).decide, approval_id, actor=actor, approve=False, reason=body.reason),
    )


@router.get("/missions/{mission_id}", summary="Misión con plan, agentes, progreso y resultados")
def get_mission(mission_id: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).get, mission_id))


@router.get("/missions/{mission_id}/history", summary="Historial completo de la misión")
def history(mission_id: str, request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    _call(_engine(state).get, mission_id)
    return ok(request, _engine(state).history(mission_id))


@router.get("/missions/{mission_id}/runs", summary="Ejecuciones (intentos) de cada tarea")
def runs(mission_id: str, request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    _call(_engine(state).get, mission_id)
    return ok(request, _engine(state).runs(mission_id))


@router.get(
    "/missions/{mission_id}/report",
    response_class=PlainTextResponse,
    summary="Resultado final (Markdown)",
)
def report(mission_id: str, state: State) -> PlainTextResponse:
    return PlainTextResponse(
        _call(_engine(state).report, mission_id), media_type="text/markdown; charset=utf-8"
    )


@router.post("/missions/{mission_id}/{action}", summary="start · pause · resume · cancel")
def control(
    mission_id: str,
    action: Literal["start", "pause", "resume", "cancel"],
    request: Request,
    state: State,
    actor: Actor = "user",
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    function = {
        "start": engine.start,
        "pause": engine.pause,
        "resume": engine.resume,
        "cancel": engine.cancel_mission,
    }[action]
    return ok(request, _call(function, mission_id, actor=actor))


@router.post("/missions/{mission_id}/tasks/{task_key}/retry", summary="Reintentar una tarea")
def retry(
    mission_id: str, task_key: str, request: Request, state: State, actor: Actor = "user"
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).retry_task, mission_id, task_key, actor=actor))


@router.get("/agents", summary="Agentes: identidad, especialidad, modelo, estado y tareas")
def agents(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).agents())


@router.get("/agents/{agent_id}", summary="Un agente")
def agent(agent_id: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    found = next((a for a in _engine(state).agents() if a["id"] == agent_id), None)
    if found is None:
        raise NotFoundError(f"Agente no encontrado: {agent_id}")
    return ok(request, found)


@router.patch("/agents/{agent_id}", summary="Configurar un agente (modelo, estrategia, activo)")
def update_agent(
    agent_id: str, body: AgentUpdate, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    return ok(
        request,
        _call(
            _engine(state).update_agent,
            agent_id,
            enabled=body.enabled,
            model_key=body.model_key,
            model_strategy=body.model_strategy,
            clear_model=body.clear_model,
        ),
    )
