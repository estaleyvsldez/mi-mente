"""Esquemas del historial de ejecuciones y sus resultados."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator

from stanley.backend.db.models import ResultOutcome, RunStatus
from stanley.backend.schemas.common import (
    InputModel,
    OutputModel,
    check_json_size,
    reject_secret_keys,
)

Kind = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.-]{1,49}$")]
EntityId = Annotated[str, Field(min_length=36, max_length=36)]


class RunCreate(InputModel):
    kind: Kind
    triggered_by: Annotated[str, Field(min_length=1, max_length=100)]
    project_id: EntityId | None = None
    task_id: EntityId | None = None
    status: Literal[RunStatus.QUEUED, RunStatus.RUNNING] = RunStatus.QUEUED
    parameters: dict[str, Any] = Field(default_factory=dict)

    @field_validator("parameters")
    @classmethod
    def _safe_parameters(cls, value: dict[str, Any]) -> dict[str, Any]:
        return dict(check_json_size(reject_secret_keys(value), "parameters"))


class RunUpdate(InputModel):
    status: RunStatus
    exit_code: int | None = None
    summary: Annotated[str, Field(max_length=10_000)] | None = None


class RunRead(OutputModel):
    id: str
    kind: str
    status: RunStatus
    project_id: str | None
    task_id: str | None
    triggered_by: str
    parameters: dict[str, Any]
    exit_code: int | None
    summary: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ResultCreate(InputModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    outcome: ResultOutcome
    message: Annotated[str, Field(max_length=10_000)] = ""
    value: Any = None
    duration_ms: Annotated[int, Field(ge=0)] | None = None

    @field_validator("value")
    @classmethod
    def _safe_value(cls, value: Any) -> Any:
        return check_json_size(reject_secret_keys(value), "value")


class ResultRead(OutputModel):
    id: str
    run_id: str
    name: str
    outcome: ResultOutcome
    message: str
    value: Any
    duration_ms: int | None
    created_at: datetime
