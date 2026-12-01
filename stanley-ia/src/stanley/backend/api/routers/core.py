"""API de STANLEY CORE (``/api/v1/core``): instrucciones, misiones, planes, estados, aprobaciones.

Es la interfaz real disponible hoy (no existe frontend). Desde aquí el usuario puede enviar
instrucciones, consultar planes, tareas, estados y resultados, detener operaciones y aprobar
acciones pendientes. Nada se simula: cada misión refleja la ejecución real.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from pydantic import Field

from stanley.backend.api.deps import State, acting
from stanley.backend.api.responses import ok
from stanley.backend.errors import BackendError, ConflictError, NotFoundError
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.core import ApprovalForbidden, CoreEngine, CoreError

router = APIRouter(prefix="/core", tags=["core"])
Name = Annotated[str, Field(min_length=1, max_length=100)]


class InstructionRequest(InputModel):
    instruction: Annotated[str, Field(min_length=1, max_length=2000)]
    session_id: Annotated[str, Field(min_length=1, max_length=64)] = "default"
    actor: Name = "user"
    auto_run: bool = True
    wait: bool = True


class RunRequest(InputModel):
    wait: bool = True


class ApproveRequest(InputModel):
    approved_by: Name
    wait: bool = True


class CancelRequest(InputModel):
    actor: Name = "user"


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


def _core(state: State) -> CoreEngine:
    engine = state.modules.get("core")
    assert isinstance(engine, CoreEngine)  # noqa: S101 - registrado al crear la app
    return engine


def _call(function: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    try:
        result: dict[str, Any] = function(*args, **kwargs)
    except ApprovalForbidden as exc:
        raise ForbiddenError(str(exc)) from None
    except CoreError as exc:
        message = str(exc)
        if "desconocida" in message:
            raise NotFoundError(message) from None
        raise ConflictError(message) from None
    return result


def _status_code(response: Response, mission: dict[str, Any], created: bool) -> None:
    if mission["status"] in {"RUNNING", "PENDING", "WAITING_APPROVAL"}:
        response.status_code = 202  # aceptada, aún no terminada
    elif created:
        response.status_code = 201


@router.post(
    "/instructions",
    status_code=201,
    response_model=ApiResponse[dict[str, Any]],
    summary="Enviar una instrucción",
)
def submit(
    request: Request, response: Response, state: State, payload: InstructionRequest
) -> ApiResponse[dict[str, Any]]:
    mission = _call(
        _core(state).submit,
        payload.instruction,
        session_id=payload.session_id,
        actor=acting(request, payload.actor),
        auto_run=payload.auto_run,
        wait=payload.wait,
    )
    _status_code(response, mission, created=True)
    return ok(request, mission)


@router.get("/missions", response_model=ApiResponse[list[dict[str, Any]]])
def list_missions(
    request: Request,
    state: State,
    status: Annotated[str | None, Query(max_length=32)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ApiResponse[list[dict[str, Any]]]:
    missions = _core(state).list(status=status, limit=limit)
    summary = [
        {
            k: m.get(k)
            for k in ("id", "instruction", "status", "outcome", "created_at", "updated_at")
        }
        for m in missions
    ]
    return ok(request, summary)


@router.get("/missions/{mission_id}", response_model=ApiResponse[dict[str, Any]])
def get_mission(request: Request, state: State, mission_id: str) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_core(state).get, mission_id))


@router.post("/missions/{mission_id}/run", response_model=ApiResponse[dict[str, Any]])
def run_mission(
    request: Request, response: Response, state: State, mission_id: str, payload: RunRequest
) -> ApiResponse[dict[str, Any]]:
    mission = _call(_core(state).run, mission_id, wait=payload.wait)
    _status_code(response, mission, created=False)
    return ok(request, mission)


@router.post("/missions/{mission_id}/cancel", response_model=ApiResponse[dict[str, Any]])
def cancel_mission(
    request: Request, state: State, mission_id: str, payload: CancelRequest
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_core(state).cancel, mission_id, acting(request, payload.actor)))


@router.post(
    "/missions/{mission_id}/steps/{step_id}/approve",
    response_model=ApiResponse[dict[str, Any]],
    summary="Aprobar una acción pendiente",
)
def approve_step(
    request: Request,
    response: Response,
    state: State,
    mission_id: str,
    step_id: str,
    payload: ApproveRequest,
) -> ApiResponse[dict[str, Any]]:
    mission = _call(
        _core(state).approve,
        mission_id,
        step_id,
        acting(request, payload.approved_by),
        wait=payload.wait,
    )
    _status_code(response, mission, created=False)
    return ok(request, mission)


@router.get(
    "/capabilities",
    response_model=ApiResponse[dict[str, Any]],
    summary="Módulos, herramientas y proveedores realmente disponibles",
)
def capabilities(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _core(state).capabilities())
