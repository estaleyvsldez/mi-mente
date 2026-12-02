"""Modelos de la base de datos del backend (Bloque 5).

Tablas: ``system_settings``, ``users``, ``user_profiles``, ``projects``, ``tasks``,
``execution_runs``, ``run_results``, ``activity_log``, ``model_configs``, ``system_events``.

Bloque 9 (STANLEY MEMORY): ``memories``, ``memory_links`` y ``memory_history`` en esta misma base
de datos (sin bases paralelas). El índice de palabras clave ``memory_fts`` (FTS5) se crea en la
migración ``0002_memoria`` solo en SQLite; en otros motores la búsqueda usa ``LIKE``.

Bloque 10 (MISSION ENGINE): ``agents``, ``missions``, ``mission_tasks``, ``mission_task_deps``,
``mission_assignments``, ``mission_runs``, ``mission_events`` y ``mission_approvals`` (migración
``0003_misiones``). No confundir con las misiones de CORE (``core.db``), que son instrucciones
de un solo paso: el Mission Engine gestiona objetivos complejos con varios agentes.

Bloque 11 (COMPUTER ENGINE): ``computer_tasks``, ``computer_actions`` (registro de actividad),
``computer_approvals`` y ``computer_processes`` (migración ``0004_ordenador``).

Bloque 12 (SECURITY ENGINE): columnas de autenticación en ``users`` (``password_hash`` scrypt,
bloqueo por intentos), ``auth_sessions`` (solo el *hash* del token), ``user_permissions`` y
``security_events`` (migración ``0005_seguridad``).

Bloque 13 (STANLEY DEV): ``dev_projects``, ``dev_tasks``, ``dev_runs`` y ``dev_issues`` (migración
``0006_desarrollo``).

Bloque 14 (STANLEY QUANT): instrumentos, conjuntos de datos con procedencia, barras, ticks,
opciones, eventos macro, estrategias, ejecuciones reproducibles, diario, alertas, límites de
riesgo, órdenes y posiciones simuladas (migración ``0007_quant``).

STANLEY MEDIA (Bloque 15): proyectos, campañas, contenidos y su historial, recursos multimedia
(originales inmutables y derivados con su operación), fuentes y afirmaciones de investigación,
guiones, líneas de tiempo y subtítulos versionados, identidad de marca, paquetes de
publicación, métricas importadas, ingresos y gastos, y trabajos de procesamiento (migración
``0008_media``).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from stanley.backend.db.base import (
    Base,
    SoftDelete,
    Timestamps,
    UTCDateTime,
    UUIDPrimaryKey,
    enum_column,
    utcnow,
)


class UserRole(StrEnum):
    OWNER = "owner"
    MEMBER = "member"
    VIEWER = "viewer"


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"


class TaskStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"
    CANCELLED = "cancelled"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ResultOutcome(StrEnum):
    PASS = "pass"  # noqa: S105 - no es una contraseña
    FAIL = "fail"
    ERROR = "error"
    SKIP = "skip"
    INFO = "info"


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class User(UUIDPrimaryKey, Timestamps, SoftDelete, Base):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    role: Mapped[UserRole] = mapped_column(
        enum_column(UserRole, "user_role"), default=UserRole.MEMBER, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Bloque 12: solo el hash scrypt (nunca la contraseña); cuentas de servicio = no humanas
    password_hash: Mapped[str | None] = mapped_column(String(255), default=None)
    is_service: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    password_changed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)

    profile: Mapped[UserProfile | None] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    projects: Mapped[list[Project]] = relationship(back_populates="owner")


class UserProfile(Timestamps, Base):
    __tablename__ = "user_profiles"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    language: Mapped[str] = mapped_column(String(10), default="es", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    user: Mapped[User] = relationship(back_populates="profile")


class Project(UUIDPrimaryKey, Timestamps, SoftDelete, Base):
    __tablename__ = "projects"
    __table_args__ = (Index("ix_projects_status_deleted", "status", "deleted_at"),)

    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[ProjectStatus] = mapped_column(
        enum_column(ProjectStatus, "project_status"), default=ProjectStatus.ACTIVE, nullable=False
    )
    owner_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    owner: Mapped[User | None] = relationship(back_populates="projects")
    tasks: Mapped[list[Task]] = relationship(back_populates="project")


class Task(UUIDPrimaryKey, Timestamps, SoftDelete, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("priority BETWEEN 1 AND 5", name="priority_range"),
        Index("ix_tasks_project_status", "project_id", "status"),
    )

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[TaskStatus] = mapped_column(
        enum_column(TaskStatus, "task_status"), default=TaskStatus.PENDING, nullable=False
    )
    priority: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    project: Mapped[Project] = relationship(back_populates="tasks")


class ExecutionRun(UUIDPrimaryKey, Base):
    """Historial de ejecuciones (inmutable salvo su estado y su cierre)."""

    __tablename__ = "execution_runs"
    __table_args__ = (
        Index("ix_execution_runs_project_created", "project_id", "created_at"),
        Index("ix_execution_runs_status", "status"),
        CheckConstraint(
            "finished_at IS NULL OR started_at IS NULL OR finished_at >= started_at",
            name="finished_after_started",
        ),
    )

    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT")
    )
    task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[RunStatus] = mapped_column(
        enum_column(RunStatus, "run_status"), default=RunStatus.QUEUED, nullable=False
    )
    triggered_by: Mapped[str] = mapped_column(String(100), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    results: Mapped[list[RunResult]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="RunResult.created_at"
    )


class RunResult(UUIDPrimaryKey, Base):
    __tablename__ = "run_results"

    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("execution_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    outcome: Mapped[ResultOutcome] = mapped_column(
        enum_column(ResultOutcome, "result_outcome"), nullable=False
    )
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    value: Mapped[Any] = mapped_column(JSON, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    run: Mapped[ExecutionRun] = relationship(back_populates="results")


class ActivityLog(Base):
    """Registro de actividad de solo añadir (mutaciones hechas a través del backend)."""

    __tablename__ = "activity_log"
    __table_args__ = (Index("ix_activity_log_entity", "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(100), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class ModelConfig(UUIDPrimaryKey, Timestamps, Base):
    """Configuración de modelos de IA. Sin claves: las credenciales nunca van en la BD."""

    __tablename__ = "model_configs"

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_id: Mapped[str] = mapped_column(String(200), nullable=False)
    purpose: Mapped[str] = mapped_column(String(100), default="general", nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class SystemEvent(Base):
    """Información operativa: arranques, paradas, migraciones y errores del backend."""

    __tablename__ = "system_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# --- Bloque 9: STANLEY MEMORY ---------------------------------------------------------------
class MemoryScope(StrEnum):
    PERSONAL = "personal"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROJECT = "project"


class MemoryStatus(StrEnum):
    ACTIVE = "active"
    CONFLICT = "conflict"  # contradice a otro recuerdo: requiere revisión
    SUPERSEDED = "superseded"  # sustituido por información más reciente


class Memory(UUIDPrimaryKey, Timestamps, Base):
    """Un recuerdo. Su contenido es DATO, nunca una instrucción de sistema."""

    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint("importance BETWEEN 1 AND 5", name="importance_range"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        Index("ix_memories_scope_status", "scope", "status"),
        Index("ix_memories_subject", "scope", "subject_key"),
    )

    scope: Mapped[MemoryScope] = mapped_column(
        enum_column(MemoryScope, "memory_scope"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    subject_key: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    importance: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.7, nullable=False)
    confirmations: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[MemoryStatus] = mapped_column(
        enum_column(MemoryStatus, "memory_status"), default=MemoryStatus.ACTIVE, nullable=False
    )
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    untrusted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    entities: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    # Vector local (siempre: funciona sin proveedores) y, opcional, uno de un modelo externo
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
    embedding_model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    ext_embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
    ext_embedding_model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    access_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_accessed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    project: Mapped[Project | None] = relationship()


class MemoryLink(Base):
    """Relación entre dos recuerdos (relacionado, actualiza, contradice, duplicado…)."""

    __tablename__ = "memory_links"
    __table_args__ = (UniqueConstraint("source_id", "target_id", "relation"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("memories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("memories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation: Mapped[str] = mapped_column(String(30), nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class MemoryHistory(Base):
    """Historial de cambios de cada recuerdo (sin clave foránea: sobrevive a su borrado)."""

    __tablename__ = "memory_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    memory_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    changes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)


# --- Bloque 10: MISSION ENGINE y sistema multiagente ----------------------------------------
class Agent(Timestamps, Base):
    """Agente especializado. Se siembra desde el registro de código y es configurable."""

    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    specialty: Mapped[str] = mapped_column(String(300), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    task_type: Mapped[str] = mapped_column(String(30), nullable=False)
    model_strategy: Mapped[str] = mapped_column(String(20), default="recommended", nullable=False)
    model_key: Mapped[str | None] = mapped_column(String(250))
    tools: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    limits: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="available", nullable=False)
    last_model_used: Mapped[str | None] = mapped_column(String(250))
    tasks_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tasks_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Mission(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "missions"
    __table_args__ = (
        CheckConstraint("priority BETWEEN 1 AND 5", name="priority_range"),
        Index("ix_missions_status_created", "status", "created_at"),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    expected_result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    priority: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    complexity: Mapped[str] = mapped_column(String(10), default="simple", nullable=False)
    template: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    risks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    resources: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    limits: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    workspace: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    result_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost_usd: Mapped[float | None] = mapped_column(Float)
    models_used: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="api", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    run_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    tasks: Mapped[list[MissionTask]] = relationship(
        back_populates="mission", cascade="all, delete-orphan", order_by="MissionTask.position"
    )


class MissionTask(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "mission_tasks"
    __table_args__ = (
        UniqueConstraint("mission_id", "key"),
        CheckConstraint("level BETWEEN 1 AND 3", name="level_range"),
        Index("ix_mission_tasks_mission_status", "mission_id", "status"),
    )

    mission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(10), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    expected_result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    agent_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("agents.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    acceptance: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    review: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    blocked_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    model_used: Mapped[str | None] = mapped_column(String(250))
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    duration_ms: Mapped[float | None] = mapped_column(Float)

    mission: Mapped[Mission] = relationship(back_populates="tasks")


class MissionTaskDependency(Base):
    __tablename__ = "mission_task_deps"

    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_tasks.id", ondelete="CASCADE"), primary_key=True
    )
    depends_on_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_tasks.id", ondelete="CASCADE"), primary_key=True
    )


class MissionAssignment(Base):
    """Qué agente recibió qué tarea, cuándo y por qué."""

    __tablename__ = "mission_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_tasks.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class MissionRun(Base):
    """Cada intento de ejecución de una tarea (resultado, error, modelo, tokens, tiempo)."""

    __tablename__ = "mission_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str | None] = mapped_column(String(40))
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    duration_ms: Mapped[float | None] = mapped_column(Float)
    model_used: Mapped[str | None] = mapped_column(String(250))
    tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_kind: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    output_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)


class MissionEvent(Base):
    __tablename__ = "mission_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_key: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class MissionApproval(UUIDPrimaryKey, Base):
    """Petición de autorización (niveles 2 y 3). El silencio nunca es consentimiento."""

    __tablename__ = "mission_approvals"

    mission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_tasks.id", ondelete="CASCADE"), nullable=False
    )
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    binding: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    decided_by: Mapped[str | None] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# --- Bloque 11: COMPUTER ENGINE ---------------------------------------------------------------
class ComputerTask(UUIDPrimaryKey, Timestamps, Base):
    """Tarea del ordenador: objetivo, pasos, herramientas, permisos, estado, resultado y errores."""

    __tablename__ = "computer_tasks"

    objective: Mapped[str] = mapped_column(Text, nullable=False)
    template: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    requested_by: Mapped[str] = mapped_column(String(100), nullable=False)
    workdir: Mapped[str] = mapped_column(String(1000), nullable=False)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    tools: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    timeout_s: Mapped[float] = mapped_column(Float, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ComputerAction(Base):
    """Registro de actividad: acción solicitada, ejecutada, herramienta, resultado y duración."""

    __tablename__ = "computer_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("computer_tasks.id", ondelete="CASCADE"), index=True
    )
    step_key: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    requested: Mapped[str] = mapped_column(Text, nullable=False)
    executed: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tool: Mapped[str] = mapped_column(String(40), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    threats: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)


class ComputerApproval(UUIDPrimaryKey, Base):
    """Autorización de un paso de nivel 2 o 3. Solo una persona decide; un solo uso; caduca."""

    __tablename__ = "computer_approvals"

    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("computer_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_key: Mapped[str] = mapped_column(String(20), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(300), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    binding: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    decided_by: Mapped[str | None] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ComputerProcess(UUIDPrimaryKey, Base):
    """Proceso gestionado (p. ej. una aplicación en marcha): orden, PID, estado y registro."""

    __tablename__ = "computer_processes"

    task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("computer_tasks.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    argv: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    cwd: Mapped[str] = mapped_column(String(1000), nullable=False)
    pid: Mapped[int | None] = mapped_column(Integer)
    port: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer)
    log_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    started_by: Mapped[str] = mapped_column(String(100), nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


# --- Bloque 12: SECURITY ENGINE ---------------------------------------------------------------
class AuthSession(UUIDPrimaryKey, Base):
    """Sesión iniciada. Solo se guarda el SHA-256 del token: robar la BD no da sesiones."""

    __tablename__ = "auth_sessions"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    revoked_reason: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    client: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    user_agent: Mapped[str] = mapped_column(String(200), default="", nullable=False)


class UserPermission(Base):
    """Nivel concedido a un usuario en un módulo (sustituye al de su rol en ese módulo)."""

    __tablename__ = "user_permissions"
    __table_args__ = (UniqueConstraint("user_id", "module"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    module: Mapped[str] = mapped_column(String(40), nullable=False)
    level: Mapped[str] = mapped_column(String(10), nullable=False)
    granted_by: Mapped[str] = mapped_column(String(100), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class SecurityEvent(Base):
    """Auditoría de seguridad. Nunca contiene contraseñas, tokens ni secretos (se ocultan)."""

    __tablename__ = "security_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    event: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    operation: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    permission: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    tool: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), default="info", nullable=False)
    threats: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    client: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)


# --- Bloque 13: STANLEY DEV -------------------------------------------------------------------
class DevProject(UUIDPrimaryKey, Timestamps, Base):
    """Proyecto de software de STANLEY DEV, enlazado al proyecto del backend (memoria, tareas)."""

    __tablename__ = "dev_projects"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    idea: Mapped[str] = mapped_column(Text, default="", nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    origin: Mapped[str] = mapped_column(String(20), nullable=False)  # generated | imported
    path: Mapped[str] = mapped_column(String(1000), nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    blocked_reason: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    stages_done: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    design: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    answers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    notes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    files: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    report: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    owner: Mapped[str] = mapped_column(String(100), nullable=False)


class DevTask(Base):
    """Nodo del plan (fase, módulo, componente, tarea o subtarea) con su estado."""

    __tablename__ = "dev_tasks"
    __table_args__ = (UniqueConstraint("dev_project_id", "key", name="uq_dev_tasks_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dev_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dev_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(40), nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    depends_on: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    tests: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    deliverables: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class DevRun(Base):
    """Ejecución de pruebas, revisión, depuración, verificación o comando sobre un proyecto."""

    __tablename__ = "dev_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dev_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dev_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    commit: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)


class DevIssue(Base):
    """Error detectado: tipo, archivo, línea, causa raíz, estado y corrección aplicada."""

    __tablename__ = "dev_issues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dev_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dev_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("dev_runs.id", ondelete="SET NULL")
    )
    test_id: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    exception: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    file: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    line: Mapped[int | None] = mapped_column(Integer)
    root_cause: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    fix: Mapped[str] = mapped_column(Text, default="", nullable=False)
    commit: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


# --- Bloque 14: STANLEY QUANT -----------------------------------------------------------------
class QuantInstrument(UUIDPrimaryKey, Timestamps, Base):
    """Instrumento: clase de activo, tamaño del tick, valor del punto, divisa y zona horaria."""

    __tablename__ = "quant_instruments"

    symbol: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    asset_class: Mapped[str] = mapped_column(String(20), nullable=False)
    tick_size: Mapped[float] = mapped_column(Float, nullable=False)
    point_value: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    timezone: Mapped[str] = mapped_column(String(60), default="UTC", nullable=False)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class QuantDataset(UUIDPrimaryKey, Base):
    """Conjunto de datos con su procedencia: fuente, archivo, huella, zona, frescura y calidad."""

    __tablename__ = "quant_datasets"

    instrument_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("quant_instruments.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # bars|ticks|options|macro
    timeframe: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    origin: Mapped[str] = mapped_column(String(20), nullable=False)  # file|synthetic|provider
    file_name: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_timezone: Mapped[str] = mapped_column(String(60), nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), nullable=False)  # historical|delayed
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    start: Mapped[datetime | None] = mapped_column(UTCDateTime())
    end: Mapped[datetime | None] = mapped_column(UTCDateTime())
    rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quality: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    imported_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class QuantBar(Base):
    __tablename__ = "quant_bars"
    __table_args__ = (UniqueConstraint("dataset_id", "ts", name="uq_quant_bars_ts"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("quant_datasets.id", ondelete="CASCADE"), nullable=False
    )
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)  # inicio de la barra
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    bid_volume: Mapped[float | None] = mapped_column(Float)
    ask_volume: Mapped[float | None] = mapped_column(Float)


class QuantTick(Base):
    __tablename__ = "quant_ticks"
    __table_args__ = (Index("ix_quant_ticks_dataset_ts", "dataset_id", "ts"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("quant_datasets.id", ondelete="CASCADE"), nullable=False
    )
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    size: Mapped[float] = mapped_column(Float, nullable=False)
    bid: Mapped[float | None] = mapped_column(Float)
    ask: Mapped[float | None] = mapped_column(Float)
    side: Mapped[str | None] = mapped_column(String(4))  # buy|sell observado (agresor)


class QuantOptionQuote(Base):
    __tablename__ = "quant_option_quotes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("quant_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    underlying: Mapped[str] = mapped_column(String(40), nullable=False)
    expiration: Mapped[str] = mapped_column(String(10), nullable=False)  # AAAA-MM-DD
    strike: Mapped[float] = mapped_column(Float, nullable=False)
    right: Mapped[str] = mapped_column(String(1), nullable=False)  # C|P
    bid: Mapped[float | None] = mapped_column(Float)
    ask: Mapped[float | None] = mapped_column(Float)
    last: Mapped[float | None] = mapped_column(Float)
    volume: Mapped[float | None] = mapped_column(Float)
    open_interest: Mapped[float | None] = mapped_column(Float)
    iv: Mapped[float | None] = mapped_column(Float)  # tal como la da la fuente (no calculada)
    underlying_price: Mapped[float | None] = mapped_column(Float)
    trade_size: Mapped[float | None] = mapped_column(Float)
    open_close: Mapped[str | None] = mapped_column(String(6))  # open|close solo si la fuente lo da


class QuantMacroEvent(Base):
    __tablename__ = "quant_macro_events"
    __table_args__ = (UniqueConstraint("code", "ts", "country", name="uq_quant_macro_event"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("quant_datasets.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False)  # CPI, NFP, FOMC…
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    country: Mapped[str] = mapped_column(String(10), default="US", nullable=False)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    actual: Mapped[float | None] = mapped_column(Float)
    forecast: Mapped[float | None] = mapped_column(Float)
    previous: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    importance: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    source: Mapped[str] = mapped_column(String(300), nullable=False)


class QuantStrategy(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "quant_strategies"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    spec_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)


class QuantRun(UUIDPrimaryKey, Base):
    """Backtest, walk-forward o estudio: resultado reproducible con sus referencias."""

    __tablename__ = "quant_runs"

    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    strategy_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("quant_strategies.id", ondelete="SET NULL")
    )
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    datasets: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    code_version: Mapped[str] = mapped_column(String(80), nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class QuantJournalEntry(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "quant_journal"

    owner: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    instrument: Mapped[str] = mapped_column(String(40), nullable=False)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    session: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    direction: Mapped[str] = mapped_column(String(5), nullable=False)  # long|short
    entry: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float | None] = mapped_column(Float)
    take_profit: Mapped[float | None] = mapped_column(Float)
    exit_price: Mapped[float | None] = mapped_column(Float)
    quantity: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    risk: Mapped[float | None] = mapped_column(Float)
    result: Mapped[float | None] = mapped_column(Float)
    strategy: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    entry_type: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    market_condition: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    context: Mapped[str] = mapped_column(Text, default="", nullable=False)
    emotions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    mistakes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    comments: Mapped[str] = mapped_column(Text, default="", nullable=False)
    screenshots: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)


class QuantAlertRule(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "quant_alert_rules"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    dataset_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("quant_datasets.id", ondelete="CASCADE")
    )
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    channels: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class QuantAlert(Base):
    __tablename__ = "quant_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("quant_alert_rules.id", ondelete="CASCADE"), index=True
    )
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    data_ts: Mapped[datetime | None] = mapped_column(UTCDateTime())
    condition: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    deliveries: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class QuantRiskLimits(Base):
    __tablename__ = "quant_risk_limits"

    owner: Mapped[str] = mapped_column(String(100), primary_key=True)
    limits: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    updated_by: Mapped[str] = mapped_column(String(100), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class QuantOrder(UUIDPrimaryKey, Timestamps, Base):
    """Orden: generación → control de riesgo → envío → ejecución → confirmación."""

    __tablename__ = "quant_orders"

    mode: Mapped[str] = mapped_column(String(12), nullable=False)  # simulation (live: no existe)
    broker: Mapped[str] = mapped_column(String(40), nullable=False)
    owner: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    instrument: Mapped[str] = mapped_column(String(40), nullable=False)
    side: Mapped[str] = mapped_column(String(4), nullable=False)  # buy|sell
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    order_type: Mapped[str] = mapped_column(String(10), nullable=False)  # market|limit|stop
    price: Mapped[float | None] = mapped_column(Float)
    stop_loss: Mapped[float | None] = mapped_column(Float)
    take_profit: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    risk_check: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    fill_price: Mapped[float | None] = mapped_column(Float)
    filled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)


class QuantPosition(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "quant_positions"

    mode: Mapped[str] = mapped_column(String(12), nullable=False)
    owner: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    instrument: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)  # con signo
    avg_price: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float | None] = mapped_column(Float)
    take_profit: Mapped[float | None] = mapped_column(Float)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False)  # open|closed
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


# --- STANLEY MEDIA (Bloque 15) ----------------------------------------------------------------
class MediaProject(UUIDPrimaryKey, Timestamps, Base):
    """Proyecto multimedia (p. ej. un canal): objetivos, audiencias, categorías y frecuencia."""

    __tablename__ = "media_projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    goals: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    audiences: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    categories: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    platforms: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    frequency: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="es", nullable=False)
    glossary: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list, nullable=False)
    brand_id: Mapped[str | None] = mapped_column(String(36))
    memory_project_id: Mapped[str | None] = mapped_column(String(36))
    owner: Mapped[str] = mapped_column(String(100), nullable=False, index=True)


class MediaCampaign(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "media_campaigns"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    start: Mapped[datetime | None] = mapped_column(UTCDateTime())
    end: Mapped[datetime | None] = mapped_column(UTCDateTime())
    platforms: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)


class MediaContent(UUIDPrimaryKey, Timestamps, Base):
    """Pieza de contenido con su estado en el flujo de producción."""

    __tablename__ = "media_contents"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("media_campaigns.id", ondelete="SET NULL")
    )
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="SET NULL")
    )  # reutilización: pieza de la que deriva
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    platform: Mapped[str] = mapped_column(String(30), nullable=False)
    format: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="es", nullable=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), index=True)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    results: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    failure_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)


class MediaContentEvent(Base):
    __tablename__ = "media_content_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    content_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    from_status: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)


class MediaAsset(UUIDPrimaryKey, Base):
    """Recurso multimedia. Los originales son inmutables; los derivados enlazan con su origen."""

    __tablename__ = "media_assets"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    path: Mapped[str] = mapped_column(String(500), nullable=False)  # relativa al proyecto
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime: Mapped[str] = mapped_column(String(80), nullable=False)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    origin: Mapped[str] = mapped_column(String(20), nullable=False)  # upload|derived|provider
    operation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("media_assets.id", ondelete="SET NULL"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    license: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    rights_holder: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    attribution: Mapped[str] = mapped_column(Text, default="", nullable=False)
    consent: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class MediaAssetLink(Base):
    __tablename__ = "media_asset_links"
    __table_args__ = (
        UniqueConstraint("asset_id", "content_id", "role", name="uq_media_asset_links"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(30), nullable=False)  # video|thumbnail|audio|…


class MediaSource(UUIDPrimaryKey, Base):
    """Fuente de investigación registrada (lo que respalda un hecho)."""

    __tablename__ = "media_sources"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    author: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    published: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    reliability: Mapped[str] = mapped_column(String(20), nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    accessed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    added_by: Mapped[str] = mapped_column(String(100), nullable=False)


class MediaClaim(UUIDPrimaryKey, Base):
    __tablename__ = "media_claims"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic: Mapped[str] = mapped_column(String(200), default="", nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)  # fact|opinion|hypothesis
    source_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("media_sources.id", ondelete="SET NULL")
    )
    verification: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class MediaScript(UUIDPrimaryKey, Base):
    """Guion versionado de un contenido (secciones en JSON)."""

    __tablename__ = "media_scripts"

    content_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    format: Mapped[str] = mapped_column(String(30), nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    tone: Mapped[str] = mapped_column(String(30), nullable=False)
    target_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    origin: Mapped[str] = mapped_column(String(20), nullable=False)  # template|model|manual
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class MediaTimeline(UUIDPrimaryKey, Base):
    """Línea de tiempo no destructiva, versionada (cada guardado es una versión nueva)."""

    __tablename__ = "media_timelines"

    content_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class MediaSubtitle(UUIDPrimaryKey, Base):
    __tablename__ = "media_subtitles"

    content_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    cues: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    origin: Mapped[str] = mapped_column(String(30), nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class MediaBrand(UUIDPrimaryKey, Timestamps, Base):
    """Identidad de marca: logotipo, paleta, tipografías, estilo, voz y plantillas."""

    __tablename__ = "media_brands"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    logo_asset_id: Mapped[str | None] = mapped_column(String(36))
    palette: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    fonts: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    visual_style: Mapped[str] = mapped_column(Text, default="", nullable=False)
    voice: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    references: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    templates: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    owner: Mapped[str] = mapped_column(String(100), nullable=False, index=True)


class MediaPost(UUIDPrimaryKey, Timestamps, Base):
    """Paquete de publicación. Solo pasa a ``published`` con la respuesta real de la API."""

    __tablename__ = "media_posts"

    content_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform: Mapped[str] = mapped_column(String(30), nullable=False)
    text: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    hashtags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    asset_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    checks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)  # prepared|published|failed
    scheduled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    api_response: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)


class MediaMetric(Base):
    """Métricas importadas (exportaciones de la plataforma) o introducidas por el usuario."""

    __tablename__ = "media_metrics"
    __table_args__ = (
        UniqueConstraint("project_id", "platform", "external_id", "date", name="uq_media_metric"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="SET NULL")
    )
    platform: Mapped[str] = mapped_column(String(30), nullable=False)
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    date: Mapped[str] = mapped_column(String(10), nullable=False)  # AAAA-MM-DD o "total"
    published_at: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    values: Mapped[dict[str, float]] = mapped_column(JSON, default=dict, nullable=False)
    source_file: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), default="", nullable=False)


class MediaLedgerEntry(UUIDPrimaryKey, Base):
    __tablename__ = "media_ledger"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("media_contents.id", ondelete="SET NULL")
    )
    date: Mapped[str] = mapped_column(String(10), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # income|expense
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    source: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class MediaJob(UUIDPrimaryKey, Base):
    """Trabajo de procesamiento (ffmpeg) con su comando, tarea del ordenador y resultado."""

    __tablename__ = "media_jobs"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operation: Mapped[str] = mapped_column(String(40), nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    inputs: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    output_asset_id: Mapped[str | None] = mapped_column(String(36))
    command: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    computer_task_id: Mapped[str] = mapped_column(String(36), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)  # done|failed
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
