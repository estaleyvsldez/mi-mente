"""Servicios de proyectos y tareas."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from stanley.backend.db.base import utcnow
from stanley.backend.db.models import Project, ProjectStatus, Task, TaskStatus, User
from stanley.backend.errors import ConflictError, NotFoundError
from stanley.backend.repositories import Repository
from stanley.backend.schemas.projects import ProjectCreate, ProjectUpdate, TaskCreate, TaskUpdate
from stanley.backend.services.context import RequestContext, apply_changes, record_activity

OPEN_TASK_STATES = (TaskStatus.PENDING, TaskStatus.IN_PROGRESS, TaskStatus.BLOCKED)


class ProjectService:
    def __init__(self, session: Session, ctx: RequestContext) -> None:
        self.session = session
        self.ctx = ctx
        self.repo = Repository(session, Project)
        self.tasks = Repository(session, Task)

    def _check_owner(self, owner_id: str | None) -> None:
        if owner_id is not None and Repository(self.session, User).get(owner_id) is None:
            raise NotFoundError("El propietario no existe", details={"owner_id": owner_id})

    def create(self, data: ProjectCreate) -> Project:
        self._check_owner(data.owner_id)
        if self.repo.find_one(Project.slug == data.slug) is not None:
            raise ConflictError("Ya existe un proyecto con ese slug", details={"field": "slug"})
        project = self.repo.add(Project(**data.model_dump()))
        record_activity(self.session, self.ctx, "create", "project", project.id)
        return project

    def get(self, project_id: str) -> Project:
        project = self.repo.get(project_id)
        if project is None:
            raise NotFoundError("Proyecto no encontrado", details={"id": project_id})
        return project

    def list_page(
        self, *, status: ProjectStatus | None, limit: int, offset: int
    ) -> tuple[list[Project], int]:
        conditions = [Project.status == status] if status else []
        return self.repo.page(
            *conditions, order_by=[Project.created_at, Project.slug], limit=limit, offset=offset
        )

    def update(self, project_id: str, data: ProjectUpdate) -> Project:
        project = self.get(project_id)
        if "owner_id" in data.model_fields_set:
            self._check_owner(data.owner_id)
        changed = apply_changes(project, data)
        self.repo.flush()
        if changed:
            details = {"fields": changed}
            record_activity(self.session, self.ctx, "update", "project", project.id, details)
        return project

    def delete(self, project_id: str, *, cascade: bool) -> int:
        """Borrado controlado. Sin ``cascade`` se niega si hay tareas abiertas.

        Devuelve cuántas tareas se borraron (de forma lógica) junto con el proyecto.
        """
        project = self.get(project_id)
        open_tasks, _ = self.tasks.page(
            Task.project_id == project.id, Task.status.in_(OPEN_TASK_STATES), limit=1
        )
        if open_tasks and not cascade:
            raise ConflictError(
                "El proyecto tiene tareas abiertas; usa cascade=true para borrarlas también",
                details={"id": project_id},
            )
        now = utcnow()
        tasks = self.session.scalars(
            select(Task).where(Task.project_id == project.id, Task.deleted_at.is_(None))
        ).all()
        for task in tasks:
            task.deleted_at = now
        total = len(tasks)
        project.deleted_at = now
        self.repo.flush()
        details = {"mode": "soft", "tasks": total}
        record_activity(self.session, self.ctx, "delete", "project", project.id, details)
        return total


class TaskService:
    def __init__(self, session: Session, ctx: RequestContext) -> None:
        self.session = session
        self.ctx = ctx
        self.repo = Repository(session, Task)
        self.projects = ProjectService(session, ctx)

    def create(self, project_id: str, data: TaskCreate) -> Task:
        project = self.projects.get(project_id)
        if project.status is ProjectStatus.ARCHIVED:
            raise ConflictError("No se pueden crear tareas en un proyecto archivado")
        task = self.repo.add(Task(project_id=project.id, **data.model_dump()))
        record_activity(self.session, self.ctx, "create", "task", task.id, {"project": project.id})
        return task

    def get(self, task_id: str) -> Task:
        task = self.repo.get(task_id)
        if task is None:
            raise NotFoundError("Tarea no encontrada", details={"id": task_id})
        return task

    def list_for_project(
        self, project_id: str, *, status: TaskStatus | None, limit: int, offset: int
    ) -> tuple[list[Task], int]:
        project = self.projects.get(project_id)
        conditions = [Task.project_id == project.id]
        if status:
            conditions.append(Task.status == status)
        return self.repo.page(
            *conditions,
            order_by=[Task.priority, Task.created_at, Task.title],
            limit=limit,
            offset=offset,
        )

    def update(self, task_id: str, data: TaskUpdate) -> Task:
        task = self.get(task_id)
        changed = apply_changes(task, data)
        self.repo.flush()
        if changed:
            record_activity(self.session, self.ctx, "update", "task", task.id, {"fields": changed})
        return task

    def delete(self, task_id: str) -> None:
        task = self.get(task_id)
        task.deleted_at = utcnow()
        self.repo.flush()
        record_activity(self.session, self.ctx, "delete", "task", task.id, {"mode": "soft"})
