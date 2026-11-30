"""Salud, versión, estado, módulos, actividad y eventos del sistema."""

from __future__ import annotations

import platform
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from stanley import __version__
from stanley.backend.api.deps import Page, State, UoW
from stanley.backend.api.responses import ok, page
from stanley.backend.config import API_VERSION
from stanley.backend.db.migrate import current_revision, head_revision
from stanley.backend.errors import DatabaseUnavailableError
from stanley.backend.schemas.common import ApiResponse
from stanley.backend.schemas.system import (
    ActivityRead,
    DatabaseHealth,
    HealthRead,
    ModuleRead,
    StatusRead,
    SystemEventRead,
    VersionRead,
)
from stanley.backend.services.system import ActivityService, SystemEventService, table_counts

router = APIRouter(tags=["sistema"])


def _database_health(state: State) -> DatabaseHealth:
    try:
        latency = state.db.ping()
    except DatabaseUnavailableError:
        return DatabaseHealth(status="unavailable", engine=state.db.dialect)
    return DatabaseHealth(status="ok", latency_ms=round(latency, 2), engine=state.db.dialect)


@router.get("/health", response_model=ApiResponse[HealthRead], summary="Salud del sistema")
def health(request: Request, state: State) -> ApiResponse[HealthRead]:
    database = _database_health(state)
    overall: Literal["ok", "degraded"] = "ok" if database.status == "ok" else "degraded"
    return ok(request, HealthRead(status=overall, database=database))


@router.get("/version", response_model=ApiResponse[VersionRead], summary="Información de versión")
def version(request: Request, state: State) -> ApiResponse[VersionRead]:
    data = VersionRead(
        version=__version__,
        api_version=API_VERSION,
        python=platform.python_version(),
        schema_revision=current_revision(state.db),
        schema_head=head_revision(),
    )
    return ok(request, data)


def _modules(state: State) -> list[ModuleRead]:
    return [
        ModuleRead(name=m.name, description=m.description, contract=m.contract, status=m.status)
        for m in state.modules.modules()
    ]


@router.get("/status", response_model=ApiResponse[StatusRead], summary="Estado de los servicios")
def status(request: Request, state: State, uow: UoW) -> ApiResponse[StatusRead]:
    database = _database_health(state)
    counts: dict[str, int] = {}
    revision = None
    if database.status == "ok":
        revision = current_revision(state.db)
        with uow.transaction() as session:
            counts = table_counts(session)
            counts["startups"] = SystemEventService(session).count("startup")
    head = head_revision()
    data = StatusRead(
        status="ok" if database.status == "ok" and revision == head else "degraded",
        uptime_seconds=round(state.uptime_seconds, 1),
        database=database,
        migrations={"current": revision, "head": head, "up_to_date": revision == head},
        counts=counts,
        config=state.settings.public_view(),
        modules=_modules(state),
    )
    return ok(request, data)


@router.get(
    "/modules", response_model=ApiResponse[list[ModuleRead]], summary="Contratos de módulos"
)
def modules(request: Request, state: State) -> ApiResponse[list[ModuleRead]]:
    return ok(request, _modules(state))


@router.get("/activity", response_model=ApiResponse[list[ActivityRead]], summary="Actividad")
def activity(
    request: Request,
    uow: UoW,
    pagination: Page,
    entity_type: Annotated[str | None, Query(max_length=50)] = None,
    entity_id: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[list[ActivityRead]]:
    with uow.transaction() as session:
        items, total = ActivityService(session).list_page(
            entity_type=entity_type,
            entity_id=entity_id,
            limit=pagination.limit,
            offset=pagination.offset,
        )
        data = [ActivityRead.model_validate(i) for i in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)


@router.get("/system/events", response_model=ApiResponse[list[SystemEventRead]], summary="Eventos")
def system_events(
    request: Request,
    uow: UoW,
    pagination: Page,
    kind: Annotated[str | None, Query(max_length=30)] = None,
) -> ApiResponse[list[SystemEventRead]]:
    with uow.transaction() as session:
        items, total = SystemEventService(session).list_page(
            kind=kind, limit=pagination.limit, offset=pagination.offset
        )
        data = [SystemEventRead.model_validate(i) for i in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)
