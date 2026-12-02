"""Contratos de comunicación entre los módulos de STANLEY (versión 0.1).

Solo **interfaces** (``Protocol``) y objetos de datos. El registro empieza vacío: cada módulo
aparece como ``not_implemented`` hasta que su implementación REAL se registra con
:meth:`ModuleRegistry.register`, que comprueba que cumple el contrato. El backend registra
``cyber`` (STANLEY CYBER), ``core`` (STANLEY CORE, Bloque 7) y ``model_router`` (STANLEY MODEL
ROUTER, Bloque 8; contrato ``ModelRouter`` sin cambios), ``memory`` (Bloque 9) y
``mission_engine`` (Bloque 10; contrato ``MissionEngine`` sin cambios); el resto sigue sin
implementar.

Los contratos no dependen de FastAPI ni de la base de datos, para que los módulos puedan
ejecutarse dentro del backend o como procesos aparte.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

CONTRACT_VERSION = "0.1"


# --- objetos de datos -----------------------------------------------------------------------
@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant", "system", "tool"]
    content: str


@dataclass(frozen=True)
class AssistantReply:
    conversation_id: str
    content: str
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CompletionRequest:
    messages: Sequence[Message]
    purpose: str = "general"
    max_tokens: int = 1024
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CompletionResult:
    content: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None = None


@dataclass(frozen=True)
class MemoryItem:
    content: str
    kind: str = "fact"
    id: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MissionSpec:
    title: str
    goal: str
    project_id: str | None = None
    budget_usd: float | None = None


@dataclass(frozen=True)
class MissionStatus:
    mission_id: str
    state: Literal["draft", "approved", "running", "waiting_approval", "done", "failed"]
    detail: str = ""


@dataclass(frozen=True)
class ComputerAction:
    name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ActionResult:
    ok: bool
    output: str = ""
    error: str = ""


@dataclass(frozen=True)
class Report:
    """Informe genérico (análisis, backtest, investigación, evaluación)."""

    title: str
    summary: str
    data: Mapping[str, Any] = field(default_factory=dict)


# --- contratos ------------------------------------------------------------------------------
@runtime_checkable
class CoreAssistant(Protocol):
    def handle_message(self, conversation_id: str, text: str) -> AssistantReply: ...


@runtime_checkable
class ModelRouter(Protocol):
    def complete(self, request: CompletionRequest) -> CompletionResult: ...
    def available_models(self) -> Sequence[str]: ...


@runtime_checkable
class MemorySystem(Protocol):
    def remember(self, item: MemoryItem) -> str: ...
    def recall(self, query: str, limit: int = 5) -> Sequence[MemoryItem]: ...
    def forget(self, item_id: str) -> bool: ...


@runtime_checkable
class MissionMemory(Protocol):
    """Interfaz adicional (Bloque 9) que usa STANLEY CORE: contexto selectivo, recuerdos dichos
    por el usuario, búsqueda, memoria de proyectos y experiencias de misiones. ``MemorySystem``
    no cambia."""

    def mission_context(
        self, objective: str, *, project_id: str | None = None, session_id: str = ""
    ) -> Mapping[str, Any]: ...
    def remember_from_user(
        self, content: str, *, actor: str, source_ref: str
    ) -> Mapping[str, Any]: ...
    def search_memories(self, query: str, *, limit: int = 5) -> Sequence[Mapping[str, Any]]: ...
    def project_context(self, project: str) -> Mapping[str, Any]: ...
    def memory_exists(self, memory_id: str) -> bool: ...
    def record_mission(
        self, *, mission_id: str, instruction: str, status: str, summary: str, session_id: str
    ) -> Mapping[str, Any] | None: ...


@runtime_checkable
class MissionEngine(Protocol):
    def submit(self, spec: MissionSpec) -> str: ...
    def status(self, mission_id: str) -> MissionStatus: ...
    def cancel(self, mission_id: str) -> bool: ...


@runtime_checkable
class ComputerAgent(Protocol):
    def execute(self, action: ComputerAction) -> ActionResult: ...


@runtime_checkable
class DevService(Protocol):
    def analyze(self, path: str) -> Report: ...
    def run_tests(self, path: str) -> Report: ...


@runtime_checkable
class DevProjects(Protocol):
    """Ampliación opcional de ``DevService`` (Bloque 13): crear un proyecto a partir de una idea.

    Aditiva: ``DevService`` no cambia; CORE solo la usa si el módulo «dev» la implementa.
    """

    def request_project(self, idea: str, actor: str) -> Report: ...


@runtime_checkable
class QuantService(Protocol):
    def backtest(self, strategy: str, parameters: Mapping[str, Any]) -> Report: ...


@runtime_checkable
class QuantLab(Protocol):
    """Ampliación opcional de ``QuantService`` (Bloque 14): estado real del laboratorio.

    Aditiva: ``QuantService`` no cambia; CORE solo la usa si el módulo «quant» la implementa.
    """

    def lab_summary(self, question: str) -> Report: ...


@runtime_checkable
class MediaService(Protocol):
    def research(self, topic: str) -> Report: ...


@runtime_checkable
class MediaStudio(Protocol):
    """Ampliación opcional de ``MediaService`` (Bloque 15): estado real del estudio multimedia.

    Aditiva: ``MediaService`` no cambia; CORE solo la usa si el módulo «media» la implementa.
    """

    def studio_summary(self, request: str) -> Report: ...


@runtime_checkable
class BrainLabService(Protocol):
    def evaluate(self, model_name: str, suite: str) -> Report: ...


@runtime_checkable
class CyberModule(Protocol):
    """STANLEY CYBER (contrato v0.2): auditoría AUTORIZADA y defensa.

    Toda ejecución exige una autorización vigente; las operaciones activas, confirmación humana.
    """

    def checks(self) -> Sequence[Mapping[str, Any]]: ...

    def run_check(
        self,
        check_id: str,
        target: str,
        authorization_id: str,
        *,
        actor: str,
        params: dict[str, Any] | None = None,
        confirmation_id: str | None = None,
    ) -> Mapping[str, Any]: ...

    def report(self, run_id: str | None = None) -> Mapping[str, Any]: ...

    # --- v0.2 (Bloque 7): métodos AÑADIDOS para que STANLEY CORE respete el flujo de CYBER ---
    # Justificación: CORE debe usar autorizaciones existentes (no crearlas), pedir la confirmación
    # humana de CYBER y consultar estado y conocimiento. No cambia ningún método anterior.

    def status(self) -> Mapping[str, Any]: ...

    def find_authorization(self, target: str, operation: str) -> Mapping[str, Any] | None: ...

    def confirm(self, confirmation_id: str, approved_by: str) -> Mapping[str, Any]: ...

    def kb_search(self, query: str) -> Sequence[Mapping[str, Any]]: ...


@dataclass(frozen=True)
class ModuleSpec:
    name: str
    description: str
    contract: type[Any]


MODULES: tuple[ModuleSpec, ...] = (
    ModuleSpec("core", "STANLEY CORE: asistente, conversación y coordinación", CoreAssistant),
    ModuleSpec("model_router", "Model Router: selección de modelos y presupuesto", ModelRouter),
    ModuleSpec("memory", "Memory System: memoria a largo plazo", MemorySystem),
    ModuleSpec("mission_engine", "Mission Engine: misiones de varios pasos", MissionEngine),
    ModuleSpec("computer", "COMPUTER: agente de Windows", ComputerAgent),
    ModuleSpec("dev", "STANLEY DEV: ingeniería de software", DevService),
    ModuleSpec("quant", "STANLEY QUANT: análisis cuantitativo", QuantService),
    ModuleSpec("media", "STANLEY MEDIA: investigación y contenido", MediaService),
    ModuleSpec("brain_lab", "STANLEY BRAIN LAB: modelos propios", BrainLabService),
    ModuleSpec("cyber", "STANLEY CYBER: defensa y auditoría autorizada", CyberModule),
)


@dataclass(frozen=True)
class ModuleInfo:
    name: str
    description: str
    contract: str
    status: Literal["not_implemented", "available"]


class ModuleRegistry:
    """Registro de implementaciones. Vacío en el Bloque 5: nada está implementado."""

    def __init__(self, specs: Sequence[ModuleSpec] = MODULES) -> None:
        self._specs = {spec.name: spec for spec in specs}
        self._implementations: dict[str, object] = {}

    def register(self, name: str, implementation: object) -> None:
        spec = self._specs.get(name)
        if spec is None:
            raise KeyError(f"Módulo desconocido: {name!r}")
        if not isinstance(implementation, spec.contract):
            raise TypeError(f"La implementación no cumple el contrato {spec.contract.__name__}")
        self._implementations[name] = implementation

    def get(self, name: str) -> object | None:
        return self._implementations.get(name)

    def modules(self) -> list[ModuleInfo]:
        return [
            ModuleInfo(
                spec.name,
                spec.description,
                f"{spec.contract.__name__} v{CONTRACT_VERSION}",
                "available" if spec.name in self._implementations else "not_implemented",
            )
            for spec in self._specs.values()
        ]
