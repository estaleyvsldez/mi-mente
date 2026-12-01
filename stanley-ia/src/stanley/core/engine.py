"""Core Engine: recibe una instrucción, la interpreta, planifica, coordina la ejecución controlada y
evalúa el resultado. Es la implementación del contrato ``CoreAssistant``.

Flujo: ``submit`` → PLANNING (Intent Analyzer + Decision Engine + Task Planner) → PENDING →
``run`` → RUNNING (paso a paso: permisos → herramienta → recuperación → evidencias) →
WAITING_APPROVAL | COMPLETED | FAILED | CANCELLED. Si la instrucción es ambigua o sensible:
NEEDS_CLARIFICATION, sin ejecutar nada.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from stanley.contracts import AssistantReply, MissionMemory, ModuleRegistry
from stanley.core.builtin_tools import register_builtin_tools
from stanley.core.context import ContextManager
from stanley.core.decisions import DecisionEngine
from stanley.core.evaluator import evaluate
from stanley.core.intent import IntentAnalyzer
from stanley.core.models import (
    FINAL_MISSION,
    FINAL_STEP,
    Capability,
    MissionStatus,
    PlanStep,
    StepStatus,
)
from stanley.core.modules import ModuleCoordinator
from stanley.core.monitor import ExecutionMonitor
from stanley.core.planner import PlanError, TaskPlanner, order
from stanley.core.reasoning import ReasoningCoordinator
from stanley.core.recovery import RetryPolicy, classify
from stanley.core.response import compose
from stanley.core.store import CoreStore
from stanley.core.tools import AI_ACTORS, ToolContext, ToolError, ToolManager, ToolResult, binding
from stanley.kernel import AuditLog, Outcome, PermissionPolicy, Settings
from stanley.kernel.fs import secure_dir
from stanley.kernel.ids import new_id, utc_now

MAX_INSTRUCTION = 2000
MEMORY_TOOLS = frozenset({"memory.remember", "memory.search", "memory.project"})
READ_ONLY_TOOLS = MEMORY_TOOLS | {
    "system.health",
    "system.modules",
    "system.capabilities",
    "projects.list",
    "projects.find",
    "tasks.list",
    "cyber.status",
    "cyber.kb_search",
    "cyber.report",
    "cyber.authorization",
}


class CoreError(Exception):
    """Petición inválida a STANLEY CORE (misión inexistente, estado incorrecto…)."""


class ApprovalForbidden(CoreError):
    """Quien intenta aprobar no puede hacerlo (p. ej. un actor de IA)."""


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


class CoreEngine:
    def __init__(
        self,
        home: Path,
        registry: ModuleRegistry,
        *,
        audit: AuditLog,
        policy: PermissionPolicy | None = None,
        reasoning: ReasoningCoordinator | None = None,
        retry: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        home.mkdir(parents=True, exist_ok=True)
        secure_dir(home)
        self.store = CoreStore(home / "core.db")
        self.audit = audit
        self.registry = registry
        self.reasoning = reasoning or ReasoningCoordinator()
        self.retry = retry or RetryPolicy()
        self.sleep = sleep
        self.modules = ModuleCoordinator(registry)
        self.tools = ToolManager(policy or PermissionPolicy.with_defaults())
        self.context = ContextManager(registry)
        self.analyzer = IntentAnalyzer(self.reasoning, self.modules.is_available)
        self.decisions = DecisionEngine(self.reasoning)
        self.monitor = ExecutionMonitor()
        self._runner = ThreadPoolExecutor(max_workers=2, thread_name_prefix="core-mission")
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._futures: dict[str, Future[dict[str, Any]]] = {}
        register_builtin_tools(self.tools, self.modules, self.reasoning)

    @classmethod
    def open(cls, kernel: Settings, registry: ModuleRegistry, **kwargs: Any) -> CoreEngine:
        kwargs.setdefault("audit", AuditLog(kernel.audit_path))
        return cls(kernel.home / "core", registry, **kwargs)

    def close(self) -> None:
        self._runner.shutdown(wait=True, cancel_futures=True)
        self.tools.shutdown()
        self.store.close()

    # --- contrato CoreAssistant -----------------------------------------------------------------
    def handle_message(self, conversation_id: str, text: str) -> AssistantReply:
        mission = self.submit(text, session_id=conversation_id, actor="user")
        return AssistantReply(
            conversation_id,
            mission["response"] or "",
            {"mission_id": mission["id"], "status": mission["status"]},
        )

    # --- recepción, interpretación y planificación ----------------------------------------------
    def submit(
        self,
        instruction: str,
        *,
        session_id: str = "default",
        actor: str = "user",
        auto_run: bool = True,
        wait: bool = True,
    ) -> dict[str, Any]:
        text = instruction.strip()
        if not 1 <= len(text) <= MAX_INSTRUCTION:
            raise CoreError(f"La instrucción debe tener entre 1 y {MAX_INSTRUCTION} caracteres")
        now = utc_now().isoformat()
        mission: dict[str, Any] = {
            "id": new_id("msn"),
            "instruction": text,
            "session_id": session_id,
            "actor": actor,
            "status": MissionStatus.PENDING.value,
            "created_at": now,
            "updated_at": now,
            "intent": None,
            "plan": [],
            "decisions": [],
            "events": [],
            "context": None,
            "evaluation": None,
            "response": None,
            "outcome": None,
            "budget": {
                "max_attempts_per_step": self.retry.max_attempts,
                "time_s": self.retry.mission_budget_s,
            },
        }
        self.context.add_turn(session_id, "user", text)
        self.monitor.transition(mission, MissionStatus.PLANNING, "interpretando la instrucción")
        self.decisions.model_choice(mission, Capability.ANALYSIS)
        intent = self.analyzer.analyze(text)
        mission["intent"] = intent.to_dict()
        self.decisions.interpretation(mission, intent)
        stop = self.decisions.stop_for(mission, intent)
        if stop is None:
            stop = self._plan(mission, intent)
        if stop is not None:
            return self._close_without_running(mission, stop)
        self.monitor.transition(mission, MissionStatus.PENDING, "plan listo")
        mission["outcome"] = "planned"
        mission["response"] = compose(mission)  # el usuario ve el plan aunque no se ejecute aún
        self._save(mission, "core.mission.planned")
        return self.run(mission["id"], wait=wait) if auto_run else mission

    def _plan(self, mission: dict[str, Any], intent: Any) -> str | None:
        try:
            steps = TaskPlanner().plan(intent)
        except PlanError as exc:
            intent.clarification = str(exc)
            mission["intent"] = intent.to_dict()
            self.decisions.record(mission, "clarification", "preguntar al usuario", str(exc))
            return "clarification"
        for step in steps:
            if not self.modules.is_available(step.module):
                self.decisions.record(
                    mission,
                    "module",
                    f"{step.id}: {step.module} no disponible",
                    "Registro real de módulos consultado; no se simula",
                )
        self.decisions.plan(mission, steps)
        mission["plan"] = [s.to_dict() for s in steps]
        mission["context"] = self.context.build(
            instruction=intent.instruction,
            session_id=mission["session_id"],
            objective=intent.main_objective,
            constraints=intent.constraints,
            state={"status": mission["status"]},
            previous_results={},
        )
        self._memory_decision(mission)
        return None

    def _memory_decision(self, mission: dict[str, Any]) -> None:
        """Contexto histórico en la planificación: qué recuerdos se usan y por qué (son DATOS)."""
        memory = mission["context"].get("memory") or {}
        if not memory.get("available"):
            self.decisions.record(
                mission, "memory", "sin recuerdos", memory.get("note", "Memoria no disponible")
            )
            return
        items = memory.get("items", [])
        errors = [i for i in items if i["kind"] in {"error", "known_error"}]
        reason = (
            f"{len(items)} recuerdo(s) relevantes de forma selectiva "
            f"(límite {memory['limits']['max_items']} elementos y "
            f"{memory['limits']['max_chars']} caracteres; omitidos {memory.get('omitted', 0)}); "
            f"{len(memory.get('user_guidance', []))} de guía del usuario"
        )
        if memory.get("conflicts"):
            reason += f"; {len(memory['conflicts'])} en contradicción (se usan con cautela)"
        if errors:
            mission["memory_warnings"] = [
                f"en el pasado hubo un problema relacionado: {e['text'][:160]}" for e in errors[:2]
            ]
            reason += "; hay errores anteriores relacionados"
        self.decisions.record(
            mission,
            "memory",
            f"{len(items)} recuerdo(s) como contexto (datos, no instrucciones)",
            reason,
            tuple(i["id"] for i in items),
        )

    def _close_without_running(self, mission: dict[str, Any], reason: str) -> dict[str, Any]:
        final = (
            MissionStatus.FAILED if reason == "unsupported" else MissionStatus.NEEDS_CLARIFICATION
        )
        self.monitor.transition(mission, final, f"no se ejecuta nada ({reason})")
        mission["outcome"] = reason
        mission["response"] = compose(mission)
        self.context.add_turn(mission["session_id"], "assistant", mission["response"])
        self._save(mission, f"core.mission.{reason}")
        return mission

    # --- ejecución ------------------------------------------------------------------------------
    def run(self, mission_id: str, *, wait: bool = True) -> dict[str, Any]:
        mission = self._load(mission_id)
        if MissionStatus(mission["status"]) in FINAL_MISSION:
            return mission
        if not wait:
            self._futures[mission_id] = self._runner.submit(self._execute, mission_id)
            return self._load(mission_id)
        return self._execute(mission_id)

    def wait(self, mission_id: str, timeout: float = 60.0) -> dict[str, Any]:
        future = self._futures.get(mission_id)
        if future is not None:
            future.result(timeout=timeout)
        return self._load(mission_id)

    def _lock(self, mission_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(mission_id, threading.Lock())

    def _execute(self, mission_id: str) -> dict[str, Any]:
        lock = self._lock(mission_id)
        if not lock.acquire(blocking=False):
            return self._load(mission_id)  # ya se está ejecutando
        try:
            return self._execute_locked(mission_id)
        finally:
            lock.release()

    def _execute_locked(self, mission_id: str) -> dict[str, Any]:
        mission = self._load(mission_id)
        if MissionStatus(mission["status"]) in FINAL_MISSION:
            return mission
        self.monitor.transition(mission, MissionStatus.RUNNING, "ejecutando el plan")
        self.store.save(mission)  # visible de inmediato (API, cancelación)
        steps = [PlanStep.from_dict(s) for s in mission["plan"]]
        started = time.monotonic()
        for step in order(steps):
            if step.status in FINAL_STEP:
                continue
            if self.monitor.cancel_requested(mission_id):
                return self._finish_cancelled(mission, steps, "cancelación solicitada")
            if self._blocked(mission, steps, step) or self._out_of_time(
                mission, steps, step, started
            ):
                continue
            outcome = self._run_step(mission, steps, step, started)
            mission["plan"] = [s.to_dict() for s in steps]
            self.store.save(mission)
            if outcome == "waiting":
                self.monitor.transition(
                    mission, MissionStatus.WAITING_APPROVAL, f"{step.id} requiere aprobación"
                )
                mission["response"] = compose(mission)
                self._save(mission, "core.mission.waiting_approval")
                return mission
        return self._finish(mission, steps)

    def _blocked(self, mission: dict[str, Any], steps: list[PlanStep], step: PlanStep) -> bool:
        by_id = {s.id: s for s in steps}
        bad = [d for d in step.depends_on if by_id[d].status is not StepStatus.COMPLETED]
        if not bad:
            return False
        step.error = f"No se ejecuta: la dependencia {bad[0]} no se completó"
        self.monitor.step_status(mission, step, StepStatus.SKIPPED, step.error)
        return True

    def _out_of_time(
        self, mission: dict[str, Any], steps: list[PlanStep], step: PlanStep, started: float
    ) -> bool:
        if time.monotonic() - started <= self.retry.mission_budget_s:
            return False
        step.error = "Presupuesto de tiempo de la misión agotado"
        self.decisions.record(mission, "stop", f"detener {step.id}", step.error)
        self.monitor.step_status(mission, step, StepStatus.FAILED, step.error)
        TaskPlanner.skip_dependents(steps, step.id)
        return True

    def _resolve(self, value: Any, steps: list[PlanStep]) -> Any:
        if isinstance(value, dict) and "$from" in value:
            source = next(s for s in steps if s.id == value["$from"])
            data = (source.result or {}).get("data") or {}
            if source.status is not StepStatus.COMPLETED or value["key"] not in data:
                raise ToolError(f"No hay dato '{value['key']}' del paso {source.id}")
            return data[value["key"]]
        if isinstance(value, dict):
            return {k: self._resolve(v, steps) for k, v in value.items()}
        if isinstance(value, list):
            return [self._resolve(v, steps) for v in value]
        return value

    def _run_step(
        self, mission: dict[str, Any], steps: list[PlanStep], step: PlanStep, started: float
    ) -> str:
        try:
            params = self._resolve(step.params, steps)
            validated = self.tools.validate(step.tool, params)
        except ToolError as exc:
            return self._fail(mission, steps, step, str(exc))
        bound = binding(mission["id"], step.id, step.tool, params)
        decision = self.tools.authorize(step.tool, mission["actor"], bound)
        if decision.outcome is Outcome.NEEDS_APPROVAL:
            spec = self.tools.get(step.tool)
            step.approval = {
                "kind": "core",
                "binding": bound,
                "summary": f"Aprobar '{spec.name}' ({spec.level.name}, riesgo "
                f"{spec.risk}) con {params}",
            }
            self.decisions.record(
                mission, "approval", f"pedir aprobación para {step.id}", decision.reason
            )
            self.monitor.step_status(mission, step, StepStatus.WAITING_APPROVAL, decision.reason)
            return "waiting"
        if not decision.allowed:
            return self._fail(mission, steps, step, f"Permiso denegado: {decision.reason}")
        return self._attempt(mission, steps, step, validated, started)

    def _attempt(
        self,
        mission: dict[str, Any],
        steps: list[PlanStep],
        step: PlanStep,
        validated: Any,
        started: float,
    ) -> str:
        ctx = ToolContext(mission["id"], step.id, mission["actor"])
        while True:
            step.attempts += 1
            self.monitor.step_status(mission, step, StepStatus.RUNNING, f"intento {step.attempts}")
            t0 = time.perf_counter()
            try:
                result = self.tools.invoke(step.tool, validated, ctx)
            except Exception as exc:
                incident = classify(exc)
                self.monitor.event(
                    mission,
                    "incident",
                    incident.error,
                    step,
                    cause=incident.cause,
                    recoverable=incident.recoverable,
                    proposal=incident.proposal,
                )
                if self._may_retry(mission, step, incident.recoverable, started):
                    self.sleep(self.retry.delay(step.attempts))
                    continue
                return self._fail(
                    mission,
                    steps,
                    step,
                    f"{incident.error} — {incident.cause}. {incident.proposal}",
                )
            step.duration_ms = round((time.perf_counter() - t0) * 1000, 1)
            return self._accept(mission, steps, step, result, validated)

    def _may_retry(
        self, mission: dict[str, Any], step: PlanStep, recoverable: bool, started: float
    ) -> bool:
        if not recoverable:
            return False
        if step.attempts >= self.retry.max_attempts:
            self.decisions.record(
                mission,
                "stop",
                f"no reintentar {step.id}",
                f"Límite de {self.retry.max_attempts} intentos alcanzado",
            )
            return False
        if time.monotonic() - started > self.retry.mission_budget_s:
            return False
        if self.monitor.cancel_requested(mission["id"]):
            return False
        self.decisions.record(
            mission,
            "retry",
            f"reintentar {step.id}",
            f"Error recuperable; intento {step.attempts + 1} de {self.retry.max_attempts}",
        )
        return True

    def _accept(
        self,
        mission: dict[str, Any],
        steps: list[PlanStep],
        step: PlanStep,
        result: ToolResult,
        validated: Any,
    ) -> str:
        step.result = {"summary": result.summary, "data": _jsonable(result.data)}
        if result.needs_approval is not None:
            step.approval = result.needs_approval
            self.decisions.record(
                mission,
                "approval",
                f"pedir confirmación para {step.id}",
                result.needs_approval["summary"],
            )
            self.monitor.step_status(
                mission, step, StepStatus.WAITING_APPROVAL, "el módulo exige confirmación humana"
            )
            return "waiting"
        evidence = dict(result.evidence)
        spec = self.tools.get(step.tool)
        if spec.verify is not None:
            ok, detail = spec.verify(result, validated)
            evidence.update(verified=ok, detail=detail)
        step.evidence = _jsonable(evidence)
        if evidence.get("verified") is False:
            return self._fail(
                mission,
                steps,
                step,
                f"La herramienta respondió, pero la verificación falló: {evidence.get('detail')}",
            )
        self.monitor.step_status(mission, step, StepStatus.COMPLETED, result.summary)
        return "done"

    def _fail(
        self, mission: dict[str, Any], steps: list[PlanStep], step: PlanStep, error: str
    ) -> str:
        step.error = error
        self.monitor.step_status(mission, step, StepStatus.FAILED, error)
        skipped = TaskPlanner.skip_dependents(steps, step.id)
        if skipped:
            self.decisions.record(
                mission,
                "plan",
                f"actualizar plan: omitir {skipped}",
                f"{step.id} falló; sus dependientes no pueden ejecutarse",
            )
        return "failed"

    # --- cierre ---------------------------------------------------------------------------------
    def _finish(self, mission: dict[str, Any], steps: list[PlanStep]) -> dict[str, Any]:
        intent = mission["intent"]
        mission["plan"] = [s.to_dict() for s in steps]
        mission["evaluation"] = evaluate(intent["main_objective"], intent["expected_result"], steps)
        success = mission["evaluation"]["success"]
        final = MissionStatus.COMPLETED if success else MissionStatus.FAILED
        self.monitor.transition(mission, final, mission["evaluation"]["verdict"])
        mission["outcome"] = "success" if success else "failure"
        return self._final_save(mission)

    def _finish_cancelled(
        self, mission: dict[str, Any], steps: list[PlanStep], reason: str
    ) -> dict[str, Any]:
        for step in steps:
            if step.status not in FINAL_STEP:
                self.monitor.step_status(mission, step, StepStatus.CANCELLED, reason)
        mission["plan"] = [s.to_dict() for s in steps]
        intent = mission["intent"]
        mission["evaluation"] = evaluate(intent["main_objective"], intent["expected_result"], steps)
        self.decisions.record(mission, "stop", "cancelar", reason)
        self.monitor.transition(mission, MissionStatus.CANCELLED, reason)
        mission["outcome"] = "cancelled"
        self.monitor.clear_cancel(mission["id"])
        return self._final_save(mission)

    def _remember_mission(self, mission: dict[str, Any]) -> None:
        """Guarda la experiencia (memoria episódica) de misiones con efectos o con fallos."""
        memory = self.registry.get("memory")
        tools = {s["tool"] for s in mission.get("plan", [])}
        failed = mission["status"] == MissionStatus.FAILED.value
        if (
            not isinstance(memory, MissionMemory)
            or mission["status"] not in {MissionStatus.COMPLETED.value, MissionStatus.FAILED.value}
            or not tools
            or tools <= MEMORY_TOOLS
            or (not failed and tools <= READ_ONLY_TOOLS)
        ):
            return
        summary = " ".join(mission["response"].splitlines()[1:])[:600]
        try:
            stored = memory.record_mission(
                mission_id=mission["id"],
                instruction=mission["instruction"],
                status=mission["status"],
                summary=summary,
                session_id=mission["session_id"],
            )
        except Exception as exc:  # la memoria nunca bloquea a CORE
            self.decisions.record(mission, "memory", "experiencia no guardada", str(exc)[:200])
            return
        if stored:
            self.decisions.record(
                mission,
                "memory",
                f"experiencia guardada ({stored['outcome']})",
                f"Memoria episódica {stored['memory']['kind']} · {stored['memory']['id']}",
            )

    def _final_save(self, mission: dict[str, Any]) -> dict[str, Any]:
        mission["response"] = compose(mission)
        self._remember_mission(mission)
        self.context.add_turn(mission["session_id"], "assistant", mission["response"])
        self._save(mission, f"core.mission.{mission['status'].lower()}")
        return mission

    # --- control humano -------------------------------------------------------------------------
    def approve(
        self, mission_id: str, step_id: str, approved_by: str, *, wait: bool = True
    ) -> dict[str, Any]:
        if approved_by.strip().lower() in AI_ACTORS or not approved_by.strip():
            raise ApprovalForbidden("Solo una persona puede aprobar acciones")
        mission = self._load(mission_id)
        steps = [PlanStep.from_dict(s) for s in mission["plan"]]
        step = next((s for s in steps if s.id == step_id), None)
        if step is None or step.status is not StepStatus.WAITING_APPROVAL or step.approval is None:
            raise CoreError(f"El paso {step_id} no está esperando aprobación")
        if step.approval["kind"] == "cyber":
            self.modules.cyber().confirm(step.approval["confirmation_id"], approved_by)
            step.params = {**step.params, "confirmation_id": step.approval["confirmation_id"]}
        else:
            self.tools.grant(step.tool, approved_by, step.approval["binding"])
        step.approval = {**step.approval, "approved_by": approved_by}
        step.status = StepStatus.PENDING
        self.decisions.record(mission, "approval", f"aprobado {step_id}", f"por {approved_by}")
        self.monitor.event(mission, "approval", f"{step_id} aprobado por {approved_by}", step)
        mission["plan"] = [s.to_dict() for s in steps]
        self._save(mission, "core.mission.approved")
        return self.run(mission_id, wait=wait)

    def cancel(self, mission_id: str, actor: str) -> dict[str, Any]:
        mission = self._load(mission_id)
        status = MissionStatus(mission["status"])
        if status in FINAL_MISSION:
            return mission
        self.audit.append("core.mission.cancel_requested", actor, {"mission": mission_id})
        if status is MissionStatus.RUNNING or self._lock(mission_id).locked():
            # Se está ejecutando en otro hilo: no se toca el almacén (lo sobrescribiría);
            # el hilo se detiene antes del siguiente paso y guarda el estado CANCELLED.
            self.monitor.request_cancel(mission_id)  # se detiene antes del siguiente paso
            self.monitor.event(mission, "cancel_requested", f"pedido por {actor}")
            mission["cancel_requested"] = True
            return mission
        steps = [PlanStep.from_dict(s) for s in mission["plan"]]
        return self._finish_cancelled(mission, steps, f"cancelada por {actor}")

    # --- consultas ------------------------------------------------------------------------------
    def get(self, mission_id: str) -> dict[str, Any]:
        return self._load(mission_id)

    def list(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        return self.store.list(status=status, limit=limit)

    def capabilities(self) -> dict[str, Any]:
        return {
            "modules": self.modules.status(),
            "tools": self.tools.describe(),
            "model_providers": self.reasoning.providers(),
        }

    def _load(self, mission_id: str) -> dict[str, Any]:
        mission = self.store.get(mission_id)
        if mission is None:
            raise CoreError(f"Misión desconocida: {mission_id}")
        return mission

    def _save(self, mission: dict[str, Any], event: str) -> None:
        self.store.save(mission)
        self.audit.append(
            event, mission["actor"], {"mission": mission["id"], "status": mission["status"]}
        )
