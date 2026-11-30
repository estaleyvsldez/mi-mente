"""Esquemas de proyectos y tareas."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import AwareDatetime, Field

from stanley.backend.db.models import ProjectStatus, TaskStatus
from stanley.backend.schemas.common import InputModel, OutputModel

Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{1,63}$")]
Name = Annotated[str, Field(min_length=1, max_length=200)]
Description = Annotated[str, Field(max_length=10_000)]
Priority = Annotated[int, Field(ge=1, le=5)]
EntityId = Annotated[str, Field(min_length=36, max_length=36)]


class ProjectCreate(InputModel):
    slug: Slug
    name: Name
    description: Description = ""
    owner_id: EntityId | None = None


class ProjectUpdate(InputModel):
    name: Name | None = None
    description: Description | None = None
    status: ProjectStatus | None = None
    owner_id: EntityId | None = None


class ProjectRead(OutputModel):
    id: str
    slug: str
    name: str
    description: str
    status: ProjectStatus
    owner_id: str | None
    created_at: datetime
    updated_at: datetime


class TaskCreate(InputModel):
    title: Name
    description: Description = ""
    priority: Priority = 3
    status: TaskStatus = TaskStatus.PENDING
    due_at: AwareDatetime | None = None


class TaskUpdate(InputModel):
    title: Name | None = None
    description: Description | None = None
    priority: Priority | None = None
    status: TaskStatus | None = None
    due_at: AwareDatetime | None = None


class TaskRead(OutputModel):
    id: str
    project_id: str
    title: str
    description: str
    status: TaskStatus
    priority: int
    due_at: datetime | None
    created_at: datetime
    updated_at: datetime
