"""API de STANLEY DEV (``/api/v1/dev``): proyectos, pipeline, archivos, pruebas, errores, revisión,
historial Git y terminal.

Permisos (SECURITY ENGINE, módulo ``dev``): consultar es READ; registrar un proyecto existente,
editar archivos y responder preguntas es WRITE; crear (lo pone en marcha), aprobar y ejecutar
(pipeline, pruebas, depuración, renombrado, terminal, recuperar versiones) es EXECUTE.
Quién actúa: la persona de la sesión; una IA o un agente reciben 403.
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
from stanley.computer.engine import ComputerError
from stanley.computer.errors import ActionError
from stanley.dev.engine import DevEngine, DevError
from stanley.dev.runner import NeedsApproval

router = APIRouter(prefix="/dev", tags=["desarrollo"])


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


class ProjectIn(InputModel):
    idea: str = Field(min_length=10, max_length=10_000)
    name: str | None = Field(default=None, max_length=200)
    answers: dict[str, str] = Field(default_factory=dict, max_length=50)
    confirm_design: bool = True
    start: bool = True


class ImportIn(InputModel):
    path: str = Field(min_length=1, max_length=1000)
    name: str | None = Field(default=None, max_length=200)


class AnswersIn(InputModel):
    answers: dict[str, str] = Field(max_length=50)


class ApproveIn(InputModel):
    decision: str = Field(pattern=r"^(design|overwrite)$")


class FileIn(InputModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=1_000_000)
    base_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class RenameIn(InputModel):
    old: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,99}$")
    new: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,99}$")


class RestoreIn(InputModel):
    commit: str = Field(pattern=r"^[0-9a-f]{7,40}$")
    paths: list[str] = Field(min_length=1, max_length=50)


class CommandIn(InputModel):
    command: list[str] = Field(min_length=1, max_length=50)


def _engine(state: State) -> DevEngine:
    engine = state.modules.get("dev")
    assert isinstance(engine, DevEngine)  # noqa: S101 - registrado al crear la app
    return engine


_ERRORS: dict[str, type[BackendError]] = {
    "not_found": NotFoundError,
    "denied": ForbiddenError,
    "conflict": ConflictError,
    "busy": ConflictError,
    "invalid": DomainValidationError,
}


def _call(function: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return function(*args, **kwargs)
    except DevError as exc:
        raise _ERRORS.get(exc.kind, DomainValidationError)(str(exc)) from exc
    except NeedsApproval as exc:  # una acción de nivel 2/3 espera a una persona
        raise ConflictError(
            f"{exc}: autorízala en /ordenador y vuelve a intentarlo", details={"task": exc.task_id}
        ) from exc
    except ComputerError as exc:  # rechazada por la política del COMPUTER ENGINE
        raise ForbiddenError(str(exc)) from exc
    except ActionError as exc:  # rutas fuera de las raíces autorizadas, etc.
        error = ForbiddenError if exc.kind == "denied" else DomainValidationError
        raise error(str(exc)) from exc


@router.get("/capabilities", summary="Tipos de proyecto, generadores y modelos disponibles")
def capabilities(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _engine(state).capabilities())


@router.get("/projects", summary="Proyectos de desarrollo")
def list_projects(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).list_projects())


@router.post("/projects", status_code=201, summary="Nuevo proyecto a partir de una idea")
def create_project(
    body: ProjectIn, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    created = _call(
        engine.create,
        body.idea,
        actor=actor,
        name=body.name,
        answers=body.answers,
        confirm_design=body.confirm_design,
    )
    if body.start:
        created = _call(engine.start, created["id"], actor=actor)
    return ok(request, created)


@router.post("/projects/import", status_code=201, summary="Registrar un proyecto existente")
def import_project(
    body: ImportIn, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).import_project, body.path, actor=actor, name=body.name))


@router.get("/projects/{dev_id}", summary="Detalle (especificación, arquitectura, estado)")
def get_project(dev_id: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).detail, dev_id))


@router.get("/projects/{dev_id}/tasks", summary="Plan de tareas con su estado")
def tasks(dev_id: str, request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _call(_engine(state).tasks, dev_id))


@router.get("/projects/{dev_id}/runs", summary="Ejecuciones (pruebas, revisión, depuración…)")
def runs(
    dev_id: str,
    request: Request,
    state: State,
    kind: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _call(_engine(state).runs, dev_id, kind, limit))


@router.get("/projects/{dev_id}/issues", summary="Errores detectados y su corrección")
def issues(dev_id: str, request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _call(_engine(state).issues, dev_id))


@router.get("/projects/{dev_id}/memory", summary="Lo que STANLEY recuerda del proyecto")
def memory(dev_id: str, request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).memory_context, dev_id))


@router.get("/projects/{dev_id}/files", summary="Explorador de archivos")
def files(dev_id: str, request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _call(_engine(state).files, dev_id))


@router.get("/projects/{dev_id}/file", summary="Leer un archivo del proyecto")
def read_file(
    dev_id: str, request: Request, state: State, path: Annotated[str, Query(max_length=500)]
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).read_file, dev_id, path))


@router.put("/projects/{dev_id}/file", summary="Guardar un archivo (con checkpoint Git)")
def write_file(
    dev_id: str, body: FileIn, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    return ok(
        request,
        _call(
            engine.write_file,
            dev_id,
            body.path,
            body.content,
            actor=actor,
            base_sha256=body.base_sha256,
        ),
    )


@router.post("/projects/{dev_id}/answers", summary="Responder las preguntas del análisis")
def answer(
    dev_id: str, body: AnswersIn, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).answer, dev_id, body.answers, actor=actor))


@router.post("/projects/{dev_id}/approve", summary="Aprobar el diseño o la sobrescritura")
def approve(
    dev_id: str, body: ApproveIn, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).approve, dev_id, body.decision, actor=actor))


@router.post("/projects/{dev_id}/run", summary="Ejecutar o reanudar el pipeline")
def run(dev_id: str, request: Request, state: State, actor: Actor) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).start, dev_id, actor=actor))


@router.post("/projects/{dev_id}/test", summary="Ejecutar todas las pruebas")
def test(dev_id: str, request: Request, state: State, actor: Actor) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).test_project, dev_id, actor=actor))


@router.post("/projects/{dev_id}/debug", summary="Detectar y corregir errores reproducibles")
def debug(dev_id: str, request: Request, state: State, actor: Actor) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).debug_project, dev_id, actor=actor))


@router.post("/projects/{dev_id}/review", summary="Revisión de código")
def review(
    dev_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).review_project, dev_id, actor=actor))


@router.post("/projects/{dev_id}/rename", summary="Renombrar un símbolo (verificado con pruebas)")
def rename(
    dev_id: str, body: RenameIn, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).rename, dev_id, body.old, body.new, actor=actor))


@router.get("/projects/{dev_id}/git/log", summary="Historial de versiones")
def git_log(
    dev_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[list[dict[str, str]]]:
    return ok(request, _call(_engine(state).git_log, dev_id, actor=actor))


@router.get("/projects/{dev_id}/git/diff", summary="Cambios de un commit")
def git_diff(
    dev_id: str,
    request: Request,
    state: State,
    actor: Actor,
    commit: Annotated[str, Query(pattern=r"^[0-9a-f]{7,40}$")],
) -> ApiResponse[dict[str, str]]:
    diff = _call(_engine(state).git_diff, dev_id, commit, actor=actor)
    return ok(request, {"commit": commit, "diff": diff})


@router.post("/projects/{dev_id}/git/restore", summary="Recuperar archivos de una versión")
def restore(
    dev_id: str, body: RestoreIn, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    engine = _engine(state)
    return ok(request, _call(engine.restore, dev_id, body.commit, body.paths, actor=actor))


@router.post("/projects/{dev_id}/terminal", summary="Orden en la carpeta del proyecto")
def terminal(
    dev_id: str, body: CommandIn, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).terminal, dev_id, body.command, actor=actor))
