"""API de STANLEY MEMORY (``/api/v1/memory``).

Crear, consultar, buscar (palabras clave, similitud o híbrida), actualizar, confirmar, resolver
contradicciones y eliminar recuerdos; historial; memoria por proyecto; contexto para una misión;
ingesta de texto (conversaciones o documentos) y estadísticas.

Quién actúa: la persona de la sesión (Bloque 12). La cabecera ``X-Stanley-Actor`` solo puede
declarar que la petición la origina una IA, CORE o un agente (nunca otra persona). Una IA
(``ai``/``model``) o CORE no pueden eliminar recuerdos (403). ``/context`` muestra por defecto lo
que vería CORE (sin recuerdos sensibles).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request

from stanley.backend.api.deps import Actor, State, acting
from stanley.backend.api.responses import ok, page
from stanley.backend.errors import (
    BackendError,
    DomainValidationError,
    NotFoundError,
)
from stanley.backend.schemas.common import ApiResponse
from stanley.memory import (
    MemoryEngine,
    MemoryError_,
    MemoryNotFound,
    MemoryPermissionError,
    SecretInMemory,
)
from stanley.memory.schemas import (
    ContextQuery,
    IngestRequest,
    MemoryCreate,
    MemoryUpdate,
    SearchQuery,
)

router = APIRouter(prefix="/memory", tags=["memoria"])


def _context_actor(
    request: Request,
    declared: Annotated[str | None, Header(alias="X-Stanley-Actor", max_length=100)] = None,
) -> str:
    return acting(request, declared or "core")


ContextActor = Annotated[str, Depends(_context_actor)]


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


def _engine(state: State) -> MemoryEngine:
    engine = state.modules.get("memory")
    assert isinstance(engine, MemoryEngine)  # noqa: S101 - registrado al crear la app
    return engine


THREAT_TAG = "amenaza-inyeccion"


def _screen(state: State, text: str, actor: str, operation: str) -> list[dict[str, Any]]:
    """Threat Detector (Bloque 12) sobre el contenido que entra en la memoria.

    El texto se guarda igual (es información), pero queda marcado y registrado: si contiene
    instrucciones («ignora las reglas…»), nadie debe tratarlas como órdenes.
    """
    security = state.security
    if security is None:
        return []
    report = security.detector.scan_prompt(text)
    if not report.detected:
        return []
    threats = [t.as_dict() for t in report.threats]
    security.audit.record(
        "threat_detected",
        actor,
        result="flagged",
        module="memory",
        operation=operation,
        severity="high",
        threats=threats,
        details={"note": "contenido guardado como dato no confiable"},
    )
    return threats


def _call(function: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return function(*args, **kwargs)
    except MemoryPermissionError as exc:
        raise ForbiddenError(str(exc)) from exc
    except MemoryNotFound as exc:
        raise NotFoundError(str(exc)) from exc
    except (MemoryError_, SecretInMemory) as exc:
        raise DomainValidationError(str(exc)) from exc


@router.post("/memories", status_code=201, summary="Crear un recuerdo (clasificado y validado)")
def create(
    body: MemoryCreate, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    threats = _screen(state, body.content, actor, "POST /memory/memories")
    if threats and THREAT_TAG not in body.tags and len(body.tags) < 20:
        body = body.model_copy(update={"tags": [*body.tags, THREAT_TAG]})
    result = dict(_call(_engine(state).store, body, actor=actor))
    if threats:
        result["security"] = {"untrusted": True, "threats": threats}
    return ok(request, result)


@router.get("/memories", summary="Listar recuerdos (filtros por categoría, proyecto y estado)")
def list_memories(
    request: Request,
    state: State,
    actor: Actor,
    scope: Annotated[str | None, Query(pattern="^(personal|episodic|semantic|project)$")] = None,
    kind: Annotated[str | None, Query(max_length=40)] = None,
    project_id: Annotated[str | None, Query(max_length=36)] = None,
    status: Annotated[str | None, Query(pattern="^(active|conflict|superseded)$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApiResponse[list[dict[str, Any]]]:
    items, total = _call(
        _engine(state).list_memories,
        actor=actor,
        scope=scope,
        kind=kind,
        project_id=project_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    return page(request, items, total=total, limit=limit, offset=offset)


@router.get("/memories/{memory_id}", summary="Un recuerdo con sus relaciones")
def get_memory(
    memory_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).get, memory_id, actor=actor))


@router.patch("/memories/{memory_id}", summary="Corregir o actualizar un recuerdo")
def update_memory(
    memory_id: str, body: MemoryUpdate, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).update, memory_id, body, actor=actor))


@router.post("/memories/{memory_id}/confirm", summary="Confirmar un recuerdo (sube su confianza)")
def confirm_memory(
    memory_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).confirm, memory_id, actor=actor))


@router.post("/memories/{memory_id}/resolve", summary="Resolver una contradicción: este vale")
def resolve_memory(
    memory_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).resolve_conflict, memory_id, actor=actor))


@router.delete("/memories/{memory_id}", summary="Eliminar un recuerdo (solo una persona)")
def delete_memory(
    memory_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).delete, memory_id, actor=actor))


@router.get("/memories/{memory_id}/history", summary="Historial de cambios de un recuerdo")
def memory_history(
    memory_id: str, request: Request, state: State
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).history(memory_id))


@router.get("/history", summary="Historial de cambios de toda la memoria")
def all_history(
    request: Request, state: State, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _engine(state).history(limit=limit))


@router.post("/search", summary="Buscar: palabras clave, similitud (embeddings) o híbrida")
def search(
    body: SearchQuery, request: Request, state: State, actor: Actor
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _call(_engine(state).search, body, actor=actor))


@router.post("/context", summary="Contexto relevante y limitado para una misión")
def context(
    body: ContextQuery, request: Request, state: State, actor: ContextActor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).context_for, body, actor=actor))


@router.post("/ingest", summary="Analizar un texto y guardar solo lo importante")
def ingest(
    body: IngestRequest, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    threats = _screen(state, body.text, actor, "POST /memory/ingest")
    result = dict(_call(_engine(state).ingest, body, actor=actor))
    if threats:
        result["security"] = {"untrusted": True, "threats": threats}
    return ok(request, result)


@router.get("/projects/{project_id}", summary="Memoria de un proyecto (estado, tareas, historial)")
def project_memory(
    project_id: str, request: Request, state: State, actor: Actor
) -> ApiResponse[dict[str, Any]]:
    return ok(request, _call(_engine(state).project_memory, project_id, actor=actor))


@router.get("/conflicts", summary="Recuerdos en contradicción pendientes de revisión")
def conflicts(request: Request, state: State, actor: Actor) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _call(_engine(state).conflicts, actor=actor))


@router.get("/stats", summary="Estadísticas y categorías de la memoria")
def stats(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _engine(state).stats())
