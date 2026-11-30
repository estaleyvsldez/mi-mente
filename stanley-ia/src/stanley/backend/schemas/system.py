"""Esquemas de configuración del sistema, modelos de IA, actividad, eventos y estado."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator

from stanley.backend.schemas.common import (
    InputModel,
    OutputModel,
    check_json_size,
    reject_secret_keys,
)

SettingKey = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.]{1,99}$")]


class SettingWrite(InputModel):
    value: Any
    description: Annotated[str, Field(max_length=500)] = ""

    @field_validator("value")
    @classmethod
    def _safe_value(cls, value: Any) -> Any:
        return check_json_size(reject_secret_keys(value), "value")


class SettingRead(OutputModel):
    key: str
    value: Any
    description: str
    updated_at: datetime


class ModelConfigCreate(InputModel):
    name: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_.-]{1,99}$")]
    provider: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_.-]{1,49}$")]
    model_id: Annotated[str, Field(min_length=1, max_length=200)]
    purpose: Annotated[str, Field(min_length=1, max_length=100)] = "general"
    parameters: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = False

    @field_validator("parameters")
    @classmethod
    def _safe_parameters(cls, value: dict[str, Any]) -> dict[str, Any]:
        return dict(check_json_size(reject_secret_keys(value), "parameters"))


class ModelConfigUpdate(InputModel):
    model_id: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    purpose: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    parameters: dict[str, Any] | None = None
    enabled: bool | None = None

    @field_validator("parameters")
    @classmethod
    def _safe_parameters(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return None
        return dict(check_json_size(reject_secret_keys(value), "parameters"))


class ModelConfigRead(OutputModel):
    id: str
    name: str
    provider: str
    model_id: str
    purpose: str
    parameters: dict[str, Any]
    enabled: bool
    created_at: datetime
    updated_at: datetime


class ActivityRead(OutputModel):
    id: int
    ts: datetime
    actor: str
    action: str
    entity_type: str
    entity_id: str
    request_id: str | None
    details: dict[str, Any]


class SystemEventRead(OutputModel):
    id: int
    ts: datetime
    kind: str
    message: str
    details: dict[str, Any]


class DatabaseHealth(BaseModel):
    status: Literal["ok", "unavailable"]
    latency_ms: float | None = None
    engine: str


class HealthRead(BaseModel):
    status: Literal["ok", "degraded"]
    database: DatabaseHealth


class VersionRead(BaseModel):
    name: str = "STANLEY IA backend"
    version: str
    api_version: str
    python: str
    schema_revision: str | None
    schema_head: str


class ModuleRead(BaseModel):
    name: str
    description: str
    contract: str
    status: Literal["not_implemented", "available"]


class StatusRead(BaseModel):
    status: Literal["ok", "degraded"]
    uptime_seconds: float
    database: DatabaseHealth
    migrations: dict[str, Any]
    counts: dict[str, int]
    config: dict[str, Any]
    modules: list[ModuleRead]
