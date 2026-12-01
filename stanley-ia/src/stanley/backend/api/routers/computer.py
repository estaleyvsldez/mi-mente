"""API del Computer Engine (``/api/v1/computer``): estado, tareas, autorizaciones, historial de
actividad, procesos, archivos y comprobación de comandos.

Quién actúa: la persona de la sesión (ver :func:`stanley.backend.api.deps.get_actor`). Solo una
persona autoriza acciones de nivel 2 y 3 (403 para una IA, un agente o CORE).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from pydantic import Field

from stanley.backend.api.deps import Actor, State
from stanley.backend.api.responses import ok
from stanley.backend.errors import (
    BackendError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.computer import (
    ApprovalForbidden,
    ComputerEngine,
    ComputerError,
    TaskCreate,
    TaskNotFound,
)
from stanley.computer.errors import ActionError

router = APIRouter(prefix="/computer", tags=["ordenador"])


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


class Decision(InputModel):
    confirmation: str = Field(default="", max_length=100)
    reason: str = Field(default="", max_length=300)


class CommandCheck(InputModel):
    command: str | list[str] = Field(min_length=1)
    cwd: str | None = Field(default=None, max_length=500)


def _engine(state: State) -> ComputerEngine:
    engine = state.modules.get("computer")
    assert isinstance(engine, ComputerEngine)  # noqa: S101 - registrado al crear la app
    return engine


def _call(function: Any, *args: Any, validation: bool = False, **kwargs: Any) -> Any:
    try:
        return function(*args, **kwargs)
    except ApprovalForbidden as exc:
        raise ForbiddenError(str(exc)) from exc
    except TaskNotFound as exc:
        raise NotFoundError(str(exc)) from exc
    except ActionError as exc:
        if exc.kind == "denied":
            raise ForbiddenError(str(exc)) from exc
        if exc.kind == "not_found":
            raise NotFoundError(str(exc)) from exc
        raise DomainValidationError(str(exc)) from exc
    except ComputerError as exc:
        raise (DomainValidationError if validation else ConflictError)(str(exc)) from exc


@router.get("/status", summary="Estado del ordenador y de sus capacidades reales")
def status(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _engine(state).status())


@router.get("/actions", summary="Catálogo de acciones disponibles")
def actions(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).executor.catalog())


@router.post("/tasks", status_code=201, summary="Crear una tarea (planifica y la inicia)")
def create_task(
    body: TaskCreate, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).create, body, actor=actor, validation=True))


@router.get("/tasks", summary="Listar tareas")
def list_tasks(
    request: Request,
    state: State,
    status: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).list_tasks(status=status, limit=limit))


@router.get("/tasks/{task_id}", summary="Detalle de una tarea (pasos, resultado, errores)")
def get_task(task_id: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).get, task_id))


@router.post("/tasks/{task_id}/start", summary="Iniciar o reintentar una tarea")
def start_task(
    task_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).start, task_id, actor=actor))


@router.post("/tasks/{task_id}/pause", summary="Pausar (al terminar el paso en curso)")
def pause_task(
    task_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).pause, task_id, actor=actor))


@router.post("/tasks/{task_id}/resume", summary="Reanudar una tarea en pausa")
def resume_task(
    task_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).resume, task_id, actor=actor))


@router.post("/tasks/{task_id}/cancel", summary="Cancelar (detiene el comando en curso)")
def cancel_task(
    task_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).cancel, task_id, actor=actor))


@router.get("/approvals", summary="Autorizaciones pendientes (niveles 2 y 3)")
def approvals(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).pending_approvals())


@router.post("/approvals/{approval_id}/approve", summary="Autorizar (solo una persona)")
def approve(
    approval_id: str, body: Decision, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    return ok(
        request,
        _call(
            engine.decide,
            approval_id,
            actor=actor,
            approve=True,
            confirmation=body.confirmation,
            reason=body.reason,
        ),
    )


@router.post("/approvals/{approval_id}/reject", summary="Rechazar (solo una persona)")
def reject(
    approval_id: str, body: Decision, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    return ok(
        request, _call(engine.decide, approval_id, actor=actor, approve=False, reason=body.reason)
    )


@router.get("/history", summary="Registro de actividad (consultable)")
def history(
    request: Request,
    state: State,
    task_id: Annotated[str | None, Query(max_length=40)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(
        request,
        _engine(state).history(task_id=task_id, status=status, limit=limit, offset=offset),
    )


@router.get("/processes", summary="Procesos gestionados")
def processes(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).processes.list())


@router.get("/processes/{process_id}/logs", summary="Últimas líneas del registro de un proceso")
def process_logs(
    process_id: str,
    request: Request,
    state: State,
    tail: Annotated[int, Query(ge=1, le=2000)] = 200,
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    text = _call(
        engine.processes.logs, process_id, tail=tail, redact=engine.security.secrets.redact
    )
    return ok(request, {"process_id": process_id, "lines": text.splitlines()})


@router.post("/processes/{process_id}/stop", summary="Detener un proceso gestionado")
def stop_process(
    process_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    result = _call(engine.processes.stop, process_id)
    engine.audit.append("computer.process.stop", actor, {"process": process_id})
    return ok(request, result)


@router.get("/files", summary="Listar una carpeta autorizada")
def list_files(
    request: Request,
    state: State,
    path: Annotated[str, Query(min_length=1, max_length=500)] = ".",
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).files.list, path))


@router.post("/commands/check", summary="Evaluar un comando sin ejecutarlo (nivel y motivo)")
def check_command(
    body: CommandCheck, request: Request, state: State
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    cwd = _call(engine.files.resolve, body.cwd) if body.cwd else engine.workspace
    decision, argv = _call(engine.terminal.check, body.command, cwd)
    return ok(request, {**decision.as_dict(), "argv": argv})
