"""Tipos del Mission Engine: estados, niveles de autorización, límites y entradas validadas."""

from __future__ import annotations

from enum import IntEnum, StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MissionState(StrEnum):
    PLANNED = "PLANNED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"  # terminó, pero con tareas bloqueadas, rechazadas u omitidas
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


FINAL_MISSION = {
    MissionState.COMPLETED,
    MissionState.PARTIAL,
    MissionState.FAILED,
    MissionState.CANCELLED,
}


class TaskState(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"  # no se puede ejecutar: falta un modelo, una herramienta o una dependencia
    REJECTED = "REJECTED"  # una persona rechazó la autorización
    SKIPPED = "SKIPPED"
    CANCELLED = "CANCELLED"


FINAL_TASK = {
    TaskState.COMPLETED,
    TaskState.FAILED,
    TaskState.BLOCKED,
    TaskState.REJECTED,
    TaskState.SKIPPED,
    TaskState.CANCELLED,
}


class AuthLevel(IntEnum):
    """Niveles de autorización del Bloque 10 (sobre los N0–N3 del núcleo)."""

    AUTONOMOUS = 1  # investigar, analizar, planificar, informes
    PRIOR = 2  # modificar archivos, ejecutar pruebas o scripts, cambiar configuraciones
    EXPLICIT = 3  # eliminar, publicar, enviar, dinero, trading real, acciones irreversibles


LEVEL_LABELS = {
    1: "nivel 1 · autónomo",
    2: "nivel 2 · requiere autorización previa",
    3: "nivel 3 · requiere autorización explícita",
}


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_duration_s: float = Field(default=900, gt=0, le=24 * 3600)
    token_budget: int = Field(default=20_000, ge=0, le=2_000_000)
    max_attempts: int = Field(default=2, ge=1, le=5)
    max_parallel: int = Field(default=2, ge=1, le=4)
    max_tasks: int = Field(default=20, ge=1, le=40)
    task_timeout_s: float = Field(default=300, gt=0, le=1800)


class MissionInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paths: list[str] = Field(default_factory=list, max_length=10)
    data_file: str | None = Field(default=None, max_length=500)
    text: str | None = Field(default=None, max_length=50_000)


class MissionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    objective: str = Field(min_length=5, max_length=4000)
    name: str | None = Field(default=None, max_length=200)
    description: str = Field(default="", max_length=4000)
    priority: int = Field(default=3, ge=1, le=5)
    inputs: MissionInputs = Field(default_factory=MissionInputs)
    limits: Limits = Field(default_factory=Limits)
    project_id: str | None = Field(default=None, max_length=36)
    review: Literal["auto", "always", "never"] = "auto"
    auto_start: bool = True

    @field_validator("objective")
    @classmethod
    def _objective(cls, value: str) -> str:
        if len(value.split()) < 2:
            raise ValueError("Describe el objetivo con al menos dos palabras")
        return value


class TaskSpec(BaseModel):
    """Tarea planificada (antes de guardarse)."""

    model_config = ConfigDict(extra="forbid")
    key: str
    title: str
    objective: str
    agent: str
    action: str
    params: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    acceptance: list[dict[str, Any]] = Field(default_factory=list)
    expected_result: str = ""
    priority: int = 3
    required: bool = True
