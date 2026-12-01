"""Modelos de datos de STANLEY CORE (sin dependencias del backend)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class MissionStatus(StrEnum):
    PENDING = "PENDING"
    PLANNING = "PLANNING"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"  # final: se pidió aclaración, no se ejecutó nada


class StepStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    SKIPPED = "SKIPPED"  # no se ejecuta porque falló una dependencia


FINAL_MISSION = frozenset(
    {
        MissionStatus.COMPLETED,
        MissionStatus.FAILED,
        MissionStatus.CANCELLED,
        MissionStatus.NEEDS_CLARIFICATION,
    }
)
FINAL_STEP = frozenset(
    {StepStatus.COMPLETED, StepStatus.FAILED, StepStatus.CANCELLED, StepStatus.SKIPPED}
)

#: Transiciones permitidas de una misión (el monitor rechaza cualquier otra).
MISSION_TRANSITIONS: dict[MissionStatus, frozenset[MissionStatus]] = {
    MissionStatus.PENDING: frozenset(
        {
            MissionStatus.PLANNING,
            MissionStatus.RUNNING,
            MissionStatus.CANCELLED,
            MissionStatus.FAILED,
        }
    ),
    MissionStatus.PLANNING: frozenset(
        {
            MissionStatus.PENDING,
            MissionStatus.FAILED,
            MissionStatus.CANCELLED,
            MissionStatus.NEEDS_CLARIFICATION,
        }
    ),
    MissionStatus.NEEDS_CLARIFICATION: frozenset(),
    MissionStatus.RUNNING: frozenset(
        {
            MissionStatus.WAITING_APPROVAL,
            MissionStatus.COMPLETED,
            MissionStatus.FAILED,
            MissionStatus.CANCELLED,
        }
    ),
    MissionStatus.WAITING_APPROVAL: frozenset(
        {MissionStatus.RUNNING, MissionStatus.CANCELLED, MissionStatus.FAILED}
    ),
    MissionStatus.COMPLETED: frozenset(),
    MissionStatus.FAILED: frozenset(),
    MissionStatus.CANCELLED: frozenset(),
}


class Capability(StrEnum):
    """Capacidades que CORE puede solicitar a un modelo (las sirve el futuro Model Router)."""

    PROGRAMMING = "programming"
    ANALYSIS = "analysis"
    RESEARCH = "research"
    REASONING = "reasoning"
    WRITING = "writing"
    MATH = "math"
    TRADING = "trading"
    CYBERSECURITY = "cybersecurity"


@dataclass
class Goal:
    """Un objetivo concreto dentro de la instrucción (una instrucción puede tener varios)."""

    kind: str  # identificador de la intención (p. ej. "project.create")
    text: str  # fragmento de la instrucción que lo expresa
    entities: dict[str, Any] = field(default_factory=dict)


@dataclass
class Intent:
    instruction: str
    goals: list[Goal]
    main_objective: str
    modules: list[str]
    tools: list[str]
    required_information: list[str]
    constraints: list[str]
    expected_result: str
    sensitive_actions: list[str]
    clarification: str | None = None  # pregunta si la instrucción es ambigua o incompleta
    unsupported: list[str] = field(default_factory=list)  # capacidades/módulos no disponibles
    source: str = "rules"  # "rules" o "model:<proveedor>"
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PlanStep:
    id: str
    title: str
    tool: str
    params: dict[str, Any]
    depends_on: list[str]
    priority: int
    module: str  # responsable: "core" o el módulo especializado
    success_criteria: str
    required: bool = True
    status: StepStatus = StepStatus.PENDING
    attempts: int = 0
    result: Any = None
    evidence: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    approval: dict[str, Any] | None = None
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlanStep:
        return cls(**{**data, "status": StepStatus(data["status"])})


@dataclass(frozen=True)
class Decision:
    """Decisión importante, registrada y explicable."""

    ts: str
    kind: str  # interpretation, plan, tool, module, model, clarification, approval, stop, retry
    choice: str
    reason: str
    alternatives: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["alternatives"] = list(self.alternatives)
        return data
