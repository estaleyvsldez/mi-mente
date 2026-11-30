"""Historial de ejecuciones y resultados (sin borrado: el historial es inmutable)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request

from stanley.backend.api.deps import Page, UoW
from stanley.backend.api.responses import ok, page
from stanley.backend.db.models import RunStatus
from stanley.backend.schemas.common import ApiResponse
from stanley.backend.schemas.runs import ResultCreate, ResultRead, RunCreate, RunRead, RunUpdate
from stanley.backend.services.runs import RunService

router = APIRouter(prefix="/runs", tags=["ejecuciones"])


@router.post("", status_code=201, response_model=ApiResponse[RunRead])
def create_run(request: Request, uow: UoW, payload: RunCreate) -> ApiResponse[RunRead]:
    with uow.transaction() as session:
        data = RunRead.model_validate(RunService(session, uow.ctx).create(payload))
    return ok(request, data)


@router.get("", response_model=ApiResponse[list[RunRead]])
def list_runs(
    request: Request,
    uow: UoW,
    pagination: Page,
    project_id: Annotated[str | None, Query(max_length=36)] = None,
    task_id: Annotated[str | None, Query(max_length=36)] = None,
    status: RunStatus | None = None,
) -> ApiResponse[list[RunRead]]:
    with uow.transaction() as session:
        items, total = RunService(session, uow.ctx).list_page(
            project_id=project_id,
            task_id=task_id,
            status=status,
            limit=pagination.limit,
            offset=pagination.offset,
        )
        data = [RunRead.model_validate(r) for r in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)


@router.get("/{run_id}", response_model=ApiResponse[RunRead])
def get_run(request: Request, uow: UoW, run_id: str) -> ApiResponse[RunRead]:
    with uow.transaction() as session:
        data = RunRead.model_validate(RunService(session, uow.ctx).get(run_id))
    return ok(request, data)


@router.patch("/{run_id}", response_model=ApiResponse[RunRead])
def update_run(request: Request, uow: UoW, run_id: str, payload: RunUpdate) -> ApiResponse[RunRead]:
    with uow.transaction() as session:
        data = RunRead.model_validate(RunService(session, uow.ctx).update(run_id, payload))
    return ok(request, data)


@router.post("/{run_id}/results", status_code=201, response_model=ApiResponse[ResultRead])
def add_result(
    request: Request, uow: UoW, run_id: str, payload: ResultCreate
) -> ApiResponse[ResultRead]:
    with uow.transaction() as session:
        result = RunService(session, uow.ctx).add_result(run_id, payload)
        data = ResultRead.model_validate(result)
    return ok(request, data)


@router.get("/{run_id}/results", response_model=ApiResponse[list[ResultRead]])
def list_results(
    request: Request, uow: UoW, run_id: str, pagination: Page
) -> ApiResponse[list[ResultRead]]:
    with uow.transaction() as session:
        items, total = RunService(session, uow.ctx).list_results(
            run_id, limit=pagination.limit, offset=pagination.offset
        )
        data = [ResultRead.model_validate(r) for r in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)
