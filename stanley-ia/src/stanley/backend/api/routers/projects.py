"""Proyectos y sus tareas."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request

from stanley.backend.api.deps import Page, UoW
from stanley.backend.api.responses import ok, page
from stanley.backend.db.models import ProjectStatus, TaskStatus
from stanley.backend.schemas.common import ApiResponse
from stanley.backend.schemas.projects import (
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
    TaskCreate,
    TaskRead,
    TaskUpdate,
)
from stanley.backend.services.projects import ProjectService, TaskService

router = APIRouter(tags=["proyectos y tareas"])


@router.post("/projects", status_code=201, response_model=ApiResponse[ProjectRead])
def create_project(request: Request, uow: UoW, payload: ProjectCreate) -> ApiResponse[ProjectRead]:
    with uow.transaction() as session:
        data = ProjectRead.model_validate(ProjectService(session, uow.ctx).create(payload))
    return ok(request, data)


@router.get("/projects", response_model=ApiResponse[list[ProjectRead]])
def list_projects(
    request: Request, uow: UoW, pagination: Page, status: ProjectStatus | None = None
) -> ApiResponse[list[ProjectRead]]:
    with uow.transaction() as session:
        items, total = ProjectService(session, uow.ctx).list_page(
            status=status, limit=pagination.limit, offset=pagination.offset
        )
        data = [ProjectRead.model_validate(p) for p in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)


@router.get("/projects/{project_id}", response_model=ApiResponse[ProjectRead])
def get_project(request: Request, uow: UoW, project_id: str) -> ApiResponse[ProjectRead]:
    with uow.transaction() as session:
        data = ProjectRead.model_validate(ProjectService(session, uow.ctx).get(project_id))
    return ok(request, data)


@router.patch("/projects/{project_id}", response_model=ApiResponse[ProjectRead])
def update_project(
    request: Request, uow: UoW, project_id: str, payload: ProjectUpdate
) -> ApiResponse[ProjectRead]:
    with uow.transaction() as session:
        project = ProjectService(session, uow.ctx).update(project_id, payload)
        data = ProjectRead.model_validate(project)
    return ok(request, data)


@router.delete("/projects/{project_id}", response_model=ApiResponse[dict[str, Any]])
def delete_project(
    request: Request,
    uow: UoW,
    project_id: str,
    cascade: Annotated[bool, Query(description="Borrar también sus tareas")] = False,
) -> ApiResponse[dict[str, Any]]:
    with uow.transaction() as session:
        tasks = ProjectService(session, uow.ctx).delete(project_id, cascade=cascade)
    return ok(request, {"id": project_id, "deleted": True, "mode": "soft", "tasks_deleted": tasks})


@router.post("/projects/{project_id}/tasks", status_code=201, response_model=ApiResponse[TaskRead])
def create_task(
    request: Request, uow: UoW, project_id: str, payload: TaskCreate
) -> ApiResponse[TaskRead]:
    with uow.transaction() as session:
        data = TaskRead.model_validate(TaskService(session, uow.ctx).create(project_id, payload))
    return ok(request, data)


@router.get("/projects/{project_id}/tasks", response_model=ApiResponse[list[TaskRead]])
def list_tasks(
    request: Request,
    uow: UoW,
    project_id: str,
    pagination: Page,
    status: TaskStatus | None = None,
) -> ApiResponse[list[TaskRead]]:
    with uow.transaction() as session:
        items, total = TaskService(session, uow.ctx).list_for_project(
            project_id, status=status, limit=pagination.limit, offset=pagination.offset
        )
        data = [TaskRead.model_validate(t) for t in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)


@router.get("/tasks/{task_id}", response_model=ApiResponse[TaskRead])
def get_task(request: Request, uow: UoW, task_id: str) -> ApiResponse[TaskRead]:
    with uow.transaction() as session:
        data = TaskRead.model_validate(TaskService(session, uow.ctx).get(task_id))
    return ok(request, data)


@router.patch("/tasks/{task_id}", response_model=ApiResponse[TaskRead])
def update_task(
    request: Request, uow: UoW, task_id: str, payload: TaskUpdate
) -> ApiResponse[TaskRead]:
    with uow.transaction() as session:
        data = TaskRead.model_validate(TaskService(session, uow.ctx).update(task_id, payload))
    return ok(request, data)


@router.delete("/tasks/{task_id}", response_model=ApiResponse[dict[str, Any]])
def delete_task(request: Request, uow: UoW, task_id: str) -> ApiResponse[dict[str, Any]]:
    with uow.transaction() as session:
        TaskService(session, uow.ctx).delete(task_id)
    return ok(request, {"id": task_id, "deleted": True, "mode": "soft"})
