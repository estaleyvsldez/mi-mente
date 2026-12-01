"""Esquemas de STANLEY MEMORY: tipos de memoria, subcategorías y entradas validadas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCOPES = ("personal", "episodic", "semantic", "project")
KINDS: dict[str, tuple[str, ...]] = {
    "personal": ("preference", "instruction", "goal", "fact", "decision", "constraint"),
    "episodic": (
        "conversation",
        "experience",
        "solved_problem",
        "decision",
        "error",
        "task_result",
    ),
    "semantic": ("concept", "definition", "relation", "technical"),
    "project": (
        "status",
        "component",
        "architecture_decision",
        "pending_task",
        "known_error",
        "change",
    ),
}
KIND_LABELS = {
    "preference": "preferencia",
    "instruction": "instrucción permanente",
    "goal": "objetivo",
    "fact": "información del usuario",
    "decision": "decisión",
    "constraint": "restricción",
    "conversation": "conversación",
    "experience": "experiencia",
    "solved_problem": "problema resuelto",
    "error": "error",
    "task_result": "resultado de tarea",
    "concept": "concepto",
    "definition": "definición",
    "relation": "relación",
    "technical": "información técnica",
    "status": "estado",
    "component": "archivo o componente",
    "architecture_decision": "decisión de arquitectura",
    "pending_task": "tarea pendiente",
    "known_error": "error conocido",
    "change": "modificación",
}
SOURCES = ("user", "conversation", "mission", "document", "api", "core", "import")
Scope = Literal["personal", "episodic", "semantic", "project"]
SearchMode = Literal["hybrid", "keyword", "semantic"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MemoryCreate(Strict):
    content: str = Field(min_length=3, max_length=10_000)
    scope: Scope | None = None  # None: lo clasifica el Memory Engine
    kind: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, max_length=200)
    project_id: str | None = Field(default=None, max_length=36)
    importance: int | None = Field(default=None, ge=1, le=5)
    tags: list[str] = Field(default_factory=list, max_length=20)
    sensitive: bool | None = None
    source_type: str = "user"
    source_ref: str = Field(default="", max_length=200)
    session_id: str = Field(default="", max_length=64)

    @field_validator("source_type")
    @classmethod
    def _source(cls, value: str) -> str:
        if value not in SOURCES:
            raise ValueError(f"source_type inválido. Válidos: {list(SOURCES)}")
        return value

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        return sorted({t.strip().lower()[:40] for t in value if t.strip()})


class MemoryUpdate(Strict):
    content: str | None = Field(default=None, min_length=3, max_length=10_000)
    title: str | None = Field(default=None, max_length=200)
    kind: str | None = Field(default=None, max_length=40)
    importance: int | None = Field(default=None, ge=1, le=5)
    tags: list[str] | None = Field(default=None, max_length=20)
    sensitive: bool | None = None
    project_id: str | None = Field(default=None, max_length=36)
    status: Literal["active", "conflict", "superseded"] | None = None
    reason: str = Field(default="", max_length=300)


class SearchQuery(Strict):
    query: str = Field(min_length=1, max_length=1000)
    mode: SearchMode = "hybrid"
    scopes: list[Scope] | None = None
    project_id: str | None = Field(default=None, max_length=36)
    limit: int = Field(default=10, ge=1, le=50)
    include_superseded: bool = False


class ContextQuery(Strict):
    objective: str = Field(min_length=1, max_length=4000)
    project_id: str | None = Field(default=None, max_length=36)
    session_id: str = Field(default="", max_length=64)
    max_items: int | None = Field(default=None, ge=1, le=30)
    max_chars: int | None = Field(default=None, ge=200, le=20_000)


class IngestRequest(Strict):
    text: str = Field(min_length=1, max_length=20_000)
    source_type: str = "conversation"
    source_ref: str = Field(default="", max_length=200)
    session_id: str = Field(default="", max_length=64)
    project_id: str | None = Field(default=None, max_length=36)

    _source = field_validator("source_type")(MemoryCreate._source.__func__)  # type: ignore[attr-defined]


class MemorySettings(Strict):
    """Configuración (clave ``memory`` de ``system_settings``; editable sin tocar código)."""

    min_importance_to_store: int = Field(default=2, ge=1, le=5)
    duplicate_threshold: float = Field(default=0.9, ge=0.5, le=1.0)
    related_threshold: float = Field(default=0.2, ge=0.05, le=0.9)
    max_context_items: int = Field(default=8, ge=1, le=30)
    max_context_chars: int = Field(default=4000, ge=200, le=20_000)
    external_embedding_model: str | None = Field(default=None, max_length=250)
    use_model_classification: bool = False
    authorized_agents: list[str] = Field(default_factory=list, max_length=20)

    @classmethod
    def from_value(cls, value: Any) -> MemorySettings:
        return cls.model_validate(value) if isinstance(value, dict) else cls()
