"""Herramientas de STANLEY CORE que usan el backend (base de datos y servicios del Bloque 5).

Reutilizan los servicios existentes (transacción, validación y registro de actividad con actor
``core``). Solo hay lectura y creación: **ninguna herramienta borra ni modifica datos existentes**.
Las de creación verifican sus evidencias volviendo a leer de la base de datos.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from stanley import __version__
from stanley.backend.db import Database
from stanley.backend.db.migrate import current_revision
from stanley.backend.db.models import Project, Task
from stanley.backend.repositories import Repository
from stanley.backend.schemas.projects import ProjectCreate, TaskCreate
from stanley.backend.services.context import RequestContext
from stanley.backend.services.projects import ProjectService, TaskService
from stanley.core.planner import slugify
from stanley.core.tools import NoParams, ToolContext, ToolManager, ToolParams, ToolResult, ToolSpec
from stanley.kernel import Level


class NameParams(ToolParams):
    name: str = Field(min_length=1, max_length=200)


class ProjectCreateParams(ToolParams):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,63}$")
    description: str = Field(default="", max_length=2000)


class TaskCreateParams(ToolParams):
    project_id: str = Field(min_length=36, max_length=36)
    title: str = Field(min_length=1, max_length=200)
    priority: int = Field(default=3, ge=1, le=5)


class ProjectIdParams(ToolParams):
    project_id: str = Field(min_length=36, max_length=36)


def _ctx(tool_ctx: ToolContext) -> RequestContext:
    return RequestContext(actor=f"core:{tool_ctx.actor}", request_id=tool_ctx.mission_id)


def _project_dict(project: Project) -> dict[str, Any]:
    return {
        "id": project.id,
        "slug": project.slug,
        "name": project.name,
        "status": project.status.value,
    }


def register_backend_tools(tools: ToolManager, db: Database) -> None:
    for spec in _tool_specs(db):
        tools.register(spec)


def _tool_specs(db: Database) -> tuple[ToolSpec, ...]:
    def health(_: NoParams, ctx: ToolContext) -> ToolResult:
        latency = db.ping()
        data = {
            "database": "ok",
            "latency_ms": round(latency, 2),
            "engine": db.dialect,
            "schema": current_revision(db),
            "version": __version__,
        }
        return ToolResult(
            data,
            f"Base de datos OK ({latency:.1f} ms), esquema {data['schema']}",
            {"verified": True, "detail": "SELECT 1 respondió"},
        )

    def list_projects(_: NoParams, ctx: ToolContext) -> ToolResult:
        with db.transaction() as session:
            items, total = ProjectService(session, _ctx(ctx)).list_page(
                status=None, limit=200, offset=0
            )
            data = [_project_dict(p) for p in items]
        names = ", ".join(p["name"] for p in data[:10]) or "ninguno"
        return ToolResult(
            data,
            f"{total} proyectos: {names}",
            {"verified": True, "detail": "leído de la base de datos"},
        )

    def find_project(params: NameParams, ctx: ToolContext) -> ToolResult:
        wanted = slugify(params.name)
        with db.transaction() as session:
            items, _ = ProjectService(session, _ctx(ctx)).list_page(
                status=None, limit=200, offset=0
            )
            match = next((p for p in items if p.slug == wanted or slugify(p.name) == wanted), None)
            data = _project_dict(match) if match else None
        if data is None:
            raise LookupError(f"No existe ningún proyecto llamado «{params.name}»")
        return ToolResult(
            data,
            f"Proyecto «{data['name']}»",
            {"verified": True, "detail": f"proyecto {data['id']}"},
        )

    def create_project(params: ProjectCreateParams, ctx: ToolContext) -> ToolResult:
        with db.transaction() as session:
            project = ProjectService(session, _ctx(ctx)).create(
                ProjectCreate(slug=params.slug, name=params.name, description=params.description)
            )
            data = _project_dict(project)
        return ToolResult(data, f"Proyecto «{data['name']}» creado ({data['slug']})")

    def verify_project(result: ToolResult, params: Any) -> tuple[bool, str]:
        with db.transaction() as session:
            stored = Repository(session, Project).get(result.data["id"])
            ok = stored is not None and stored.name == params.name
        return ok, (
            "releído de la base de datos: existe"
            if ok
            else "no se encontró al releer la base de datos"
        )

    def create_task(params: TaskCreateParams, ctx: ToolContext) -> ToolResult:
        with db.transaction() as session:
            task = TaskService(session, _ctx(ctx)).create(
                params.project_id, TaskCreate(title=params.title, priority=params.priority)
            )
            data = {
                "id": task.id,
                "title": task.title,
                "project_id": task.project_id,
                "status": task.status.value,
            }
        return ToolResult(data, f"Tarea «{data['title']}» creada")

    def verify_task(result: ToolResult, params: Any) -> tuple[bool, str]:
        with db.transaction() as session:
            stored = Repository(session, Task).get(result.data["id"])
            ok = stored is not None and stored.project_id == params.project_id
        return ok, (
            "releída: pertenece al proyecto" if ok else "no se encontró la tarea en el proyecto"
        )

    def list_tasks(params: ProjectIdParams, ctx: ToolContext) -> ToolResult:
        with db.transaction() as session:
            items, total = TaskService(session, _ctx(ctx)).list_for_project(
                params.project_id, status=None, limit=200, offset=0
            )
            data: list[dict[str, Any]] = [
                {"id": t.id, "title": t.title, "status": t.status.value, "priority": t.priority}
                for t in items
            ]
        titles = ", ".join(t["title"] for t in data[:10]) or "ninguna"
        return ToolResult(
            data,
            f"{total} tareas: {titles}",
            {"verified": True, "detail": "leído de la base de datos"},
        )

    return (
        ToolSpec(
            "system.health",
            "Salud del backend",
            "Comprueba la base de datos y el esquema",
            NoParams,
            "{database, latency_ms, engine, schema, version}",
            Level.N0,
            "low",
            10,
            "core",
            health,
        ),
        ToolSpec(
            "projects.list",
            "Listar proyectos",
            "Proyectos existentes",
            NoParams,
            "lista de {id, slug, name, status}",
            Level.N0,
            "low",
            10,
            "core",
            list_projects,
        ),
        ToolSpec(
            "projects.find",
            "Localizar proyecto",
            "Busca un proyecto por nombre",
            NameParams,
            "{id, slug, name, status}",
            Level.N0,
            "low",
            10,
            "core",
            find_project,
        ),
        ToolSpec(
            "projects.create",
            "Crear proyecto",
            "Crea un proyecto (no modifica ni borra nada existente)",
            ProjectCreateParams,
            "{id, slug, name, status}",
            Level.N1,
            "low",
            10,
            "core",
            create_project,
            verify=verify_project,
        ),
        ToolSpec(
            "tasks.create",
            "Crear tarea",
            "Crea una tarea en un proyecto existente",
            TaskCreateParams,
            "{id, title, project_id, status}",
            Level.N1,
            "low",
            10,
            "core",
            create_task,
            verify=verify_task,
        ),
        ToolSpec(
            "tasks.list",
            "Listar tareas",
            "Tareas de un proyecto",
            ProjectIdParams,
            "lista de {id, title, status, priority}",
            Level.N0,
            "low",
            10,
            "core",
            list_tasks,
        ),
    )
