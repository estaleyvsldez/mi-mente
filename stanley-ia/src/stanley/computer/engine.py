"""COMPUTER ENGINE (Bloque 11): Computer Controller y Execution Monitor.

Ciclo de una tarea::

    pending → (planning) → running ⇄ waiting_approval / paused → completed | failed | cancelled

* Las secuencias de **bajo riesgo** (nivel 1) se ejecutan sin pedir permiso paso a paso.
* Un paso de nivel 2 se detiene hasta que **una persona** lo aprueba; uno de nivel 3 exige además
  escribir ``CONFIRMO <acción>``. Las aprobaciones son de un solo uso, están ligadas a los
  parámetros exactos del paso y caducan a las 24 h. Una IA, un agente o CORE nunca aprueban.
* Tiempo límite por tarea y por comando; cancelación inmediata (mata el proceso en curso);
  pausa entre pasos; reintentos con recuperación determinista (p. ej. otro puerto libre).
* **Registro de actividad** (``computer_actions``): acción solicitada, acción ejecutada,
  fecha y hora, herramienta, nivel, resultado, errores y duración. Sin secretos.
* Al reiniciar el backend, las tareas que estaban en marcha quedan en pausa (se reanudan a mano)
  y los procesos que se estaban ejecutando se marcan como detenidos.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from stanley.backend.db import Database
from stanley.backend.db.base import utcnow
from stanley.backend.db.models import ComputerAction, ComputerApproval, ComputerTask
from stanley.computer.actions import ActionExecutor, Assessment, ExecContext
from stanley.computer.apps import ApplicationController
from stanley.computer.errors import ActionError, diagnose
from stanley.computer.files import FileManager
from stanley.computer.models import (
    FINAL_STATES,
    TRANSITIONS,
    StepSpec,
    StepState,
    TaskCreate,
    TaskState,
)
from stanley.computer.planner import PlanningError, plan
from stanley.computer.processes import ProcessManager
from stanley.computer.screen import ScreenAnalyzer
from stanley.computer.terminal import TerminalManager
from stanley.contracts import ActionResult
from stanley.contracts import ComputerAction as ContractAction
from stanley.kernel import AuditLog, Settings
from stanley.kernel.actors import is_human
from stanley.security import CommandPolicy, GuardDenied, GuardRequest, SecurityEngine
from stanley.security.sandbox import SandboxedProcess

logger = logging.getLogger("stanley.computer")
APPROVAL_TTL = timedelta(hours=24)
MAX_PARALLEL = 3
_PLACEHOLDER = re.compile(r"\$\{([a-z_][a-z0-9_.]*)\}")


class ComputerError(ValueError):
    pass


class TaskNotFound(LookupError):
    pass


class ApprovalForbidden(PermissionError):
    pass


def _authorized_packages() -> frozenset[str]:
    raw = os.environ.get("STANLEY_COMPUTER_PACKAGES", "")
    return frozenset(p.strip().lower() for p in raw.split(",") if p.strip())


def _extra_roots() -> list[Path]:
    raw = os.environ.get("STANLEY_COMPUTER_ROOTS", "")
    roots = []
    for part in raw.split(os.pathsep):
        if part.strip():
            path = Path(part.strip()).expanduser()
            if path.is_dir():
                roots.append(path)
    return roots


def _lookup(context: dict[str, Any], dotted: str) -> Any:
    value: Any = context
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            raise ActionError(f"Dato no disponible todavía: ${{{dotted}}}")
        value = value[part]
    return value


def resolve(value: Any, context: dict[str, Any]) -> Any:
    """Sustituye ``${nombre}`` por datos producidos por pasos anteriores (salvo en ``content``)."""
    if isinstance(value, str):
        whole = _PLACEHOLDER.fullmatch(value)
        if whole:
            return _lookup(context, whole.group(1))
        return _PLACEHOLDER.sub(lambda m: str(_lookup(context, m.group(1))), value)
    if isinstance(value, dict):
        # El contenido de un archivo es literal: nunca se sustituye nada dentro (p. ej. ${x} en JS)
        return {k: v if k == "content" else resolve(v, context) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, context) for v in value]
    return value


def _binding(task_id: str, step_key: str, action: str, params: dict[str, Any]) -> str:
    raw = json.dumps([task_id, step_key, action, params], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


class _Run:
    """Control de una tarea en ejecución (cancelar, pausar, proceso en curso)."""

    def __init__(self) -> None:
        self.cancel = threading.Event()
        self.pause = threading.Event()
        self.process: SandboxedProcess | None = None


class ComputerEngine:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        security: SecurityEngine,
        *,
        audit: AuditLog,
        workspace: Path | None = None,
        extra_roots: list[Path] | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.security = security
        self.audit = audit
        home = settings.home
        self.workspace = (workspace or home / "workspaces" / "ordenador").resolve()
        self.files = FileManager(
            self.workspace,
            extra_roots=_extra_roots() if extra_roots is None else extra_roots,
            protected=[home],
            validator=security.inputs,
            detector=security.detector,
        )
        self.policy = CommandPolicy(
            authorized_packages=_authorized_packages(), detector=security.detector
        )
        self.terminal = TerminalManager(self.policy, security.sandbox, self.files)
        self.processes = ProcessManager(db, security.sandbox, home / "logs" / "procesos")
        self.apps = ApplicationController()
        self.screen = ScreenAnalyzer()
        self.executor = ActionExecutor(
            self.files, self.terminal, self.processes, self.apps, self.screen, security.secrets
        )
        self._pool = ThreadPoolExecutor(MAX_PARALLEL, thread_name_prefix="ordenador")
        self._runs: dict[str, _Run] = {}
        self._lock = threading.RLock()
        self.booted = False

    # --- ciclo de vida ------------------------------------------------------------------------
    def boot(self) -> list[str]:
        self.files.ensure()
        self.processes.recover()
        interrupted = []
        with self.db.transaction() as session:
            rows = session.scalars(
                select(ComputerTask).where(
                    ComputerTask.status.in_([TaskState.RUNNING, TaskState.PLANNING])
                )
            ).all()
            for row in rows:
                row.status = TaskState.PAUSED
                steps = [dict(s) for s in row.steps]
                for step in steps:
                    if step["status"] == StepState.RUNNING:
                        step["status"] = StepState.PENDING
                row.steps = steps
                interrupted.append(row.id)
        from stanley.computer import integration  # evita la importación circular con misiones

        integration.register()
        integration.bind(self)
        for task_id in interrupted:
            self._log(
                task_id,
                "",
                "system",
                "Reinicio del backend",
                "",
                "interrupted",
                1,
                error="La tarea estaba en marcha: queda en pausa hasta que la reanudes",
            )
        self.booted = True
        return interrupted

    def close(self) -> None:
        from stanley.computer import integration

        if integration.bound() is self:
            integration.bind(None)
        with self._lock:
            runs = list(self._runs.values())
        for run in runs:
            run.pause.set()
            run.cancel.set()
        self._pool.shutdown(wait=True, cancel_futures=True)
        self.processes.close()

    # --- creación -----------------------------------------------------------------------------
    def create(self, data: TaskCreate, *, actor: str) -> dict[str, Any]:
        if not is_human(actor):
            # Una IA o un agente pueden PROPONER tareas, pero quien responde es una persona.
            raise ComputerError("Una tarea del ordenador debe tener una persona responsable")
        workdir = self.files.resolve(data.workdir) if data.workdir else self.workspace
        notes: list[str] = []
        if data.steps:
            template, steps = "manual", list(data.steps)
        else:
            try:
                template, steps, notes = plan(data.objective, self.workspace)
            except PlanningError as exc:
                return self._failed_plan(data, actor, workdir, str(exc))
        prepared = [self._prepare_step(i, s) for i, s in enumerate(steps, 1)]
        tools = sorted({s["action"] for s in prepared})
        permissions = sorted({f"nivel {s['level']}" for s in prepared} | {"computer:EXECUTE"})
        with self.db.transaction() as session:
            row = ComputerTask(
                objective=data.objective,
                template=template,
                status=TaskState.PENDING,
                requested_by=actor,
                workdir=str(workdir),
                steps=prepared,
                tools=tools,
                permissions=permissions,
                params={"notes": notes, "context": {}},
                timeout_s=data.timeout_s,
            )
            session.add(row)
            session.flush()
            task_id = row.id
        self.audit.append("computer.task.create", actor, {"task": task_id, "template": template})
        if data.start:
            self.start(task_id, actor=actor)
        return self.get(task_id)

    def _prepare_step(self, index: int, spec: StepSpec) -> dict[str, Any]:
        action = self.executor.actions.get(spec.action)
        if action is None:
            raise ComputerError(f"Paso {index}: acción desconocida «{spec.action}»")
        level_hint = None
        if "${" not in json.dumps(spec.params):
            try:
                _, params = self.executor.parse(spec.action, spec.params)
                level_hint = action.assess(params, self._ctx(None, "", "user", self.workspace))
            except ActionError as exc:
                if exc.kind == "denied":
                    self.security.audit.record(
                        "tool_denied",
                        "planner",
                        result="denied",
                        module="computer",
                        operation=f"{spec.action}: {spec.title}"[:200],
                        tool=spec.action,
                        severity="high" if exc.data.get("threats") else "medium",
                        threats=list(exc.data.get("threats") or []),
                        details={"reason": str(exc)[:300], "category": exc.data.get("category")},
                    )
                    raise ComputerError(f"Paso {index} rechazado por seguridad: {exc}") from exc
                level_hint = None
        return {
            "key": f"s{index}",
            "title": spec.title,
            "action": spec.action,
            "params": spec.params,
            "optional": spec.optional,
            "retries": spec.retries,
            "level": level_hint.level if level_hint else 1,
            "level_reason": level_hint.reason if level_hint else "Se evalúa al ejecutar",
            "status": StepState.PENDING,
            "attempts": 0,
            "result": None,
            "error": "",
            "started_at": None,
            "finished_at": None,
            "duration_ms": None,
        }

    def _failed_plan(
        self, data: TaskCreate, actor: str, workdir: Path, reason: str
    ) -> dict[str, Any]:
        with self.db.transaction() as session:
            row = ComputerTask(
                objective=data.objective,
                template="sin_plan",
                status=TaskState.FAILED,
                requested_by=actor,
                workdir=str(workdir),
                steps=[],
                tools=[],
                permissions=[],
                params={"notes": [], "context": {}},
                errors=[{"step": "", "kind": "planning", "message": reason}],
                result={"summary": reason, "achieved": False},
                timeout_s=data.timeout_s,
                finished_at=utcnow(),
            )
            session.add(row)
            session.flush()
            task_id = row.id
        self._log(task_id, "", actor, data.objective, "", "failed", 0, error=reason)
        return self.get(task_id)

    # --- control ------------------------------------------------------------------------------
    def _set_status(self, task_id: str, status: TaskState, **fields: Any) -> None:
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is None:
                raise TaskNotFound(task_id)
            current = TaskState(row.status)
            if status != current and status not in TRANSITIONS[current]:
                raise ComputerError(f"No se puede pasar de {current} a {status}")
            row.status = status
            for name, value in fields.items():
                setattr(row, name, value)

    def start(self, task_id: str, *, actor: str) -> dict[str, Any]:
        task = self.get(task_id)
        status = TaskState(task["status"])
        if status in {TaskState.COMPLETED, TaskState.CANCELLED}:
            raise ComputerError(f"La tarea está {status}")
        if self._running(task_id):
            return task
        if status == TaskState.FAILED:
            self._reopen(task_id)
        fields = {} if task["started_at"] else {"started_at": utcnow()}
        self._set_status(task_id, TaskState.RUNNING, **fields)
        self._launch(task_id)
        self.audit.append("computer.task.start", actor, {"task": task_id})
        return self.get(task_id)

    def resume(self, task_id: str, *, actor: str) -> dict[str, Any]:
        task = self.get(task_id)
        if task["status"] not in {TaskState.PAUSED, TaskState.WAITING_APPROVAL}:
            raise ComputerError("Solo se reanuda una tarea en pausa o esperando autorización")
        if task["status"] == TaskState.WAITING_APPROVAL and not self._approved_pending(task_id):
            raise ComputerError("La tarea sigue esperando una autorización")
        return self.start(task_id, actor=actor)

    def pause(self, task_id: str, *, actor: str) -> dict[str, Any]:
        task = self.get(task_id)
        if task["status"] != TaskState.RUNNING:
            raise ComputerError("Solo se pausa una tarea en ejecución")
        with self._lock:
            run = self._runs.get(task_id)
        if run is not None:
            run.pause.set()  # se detiene al terminar el paso en curso
        else:
            self._set_status(task_id, TaskState.PAUSED)
        self._log(task_id, "", actor, "Pausar la tarea", "pausa solicitada", "ok", 1)
        return self.get(task_id)

    def cancel(self, task_id: str, *, actor: str) -> dict[str, Any]:
        task = self.get(task_id)
        if TaskState(task["status"]) in FINAL_STATES - {TaskState.FAILED}:
            raise ComputerError(f"La tarea ya está {task['status']}")
        with self._lock:
            run = self._runs.get(task_id)
        if run is not None:
            run.cancel.set()
            if run.process is not None:
                run.process.kill()  # interrumpe el comando en curso
            deadline = time.monotonic() + 15
            while self._running(task_id) and time.monotonic() < deadline:
                time.sleep(0.05)
        current = self.get(task_id)
        if current["status"] != TaskState.CANCELLED:
            self._finish(task_id, TaskState.CANCELLED, "Cancelada por " + actor)
        self._expire_approvals(task_id, "cancelled")
        self._log(task_id, "", actor, "Cancelar la tarea", "cancelada", "ok", 1)
        return self.get(task_id)

    def _reopen(self, task_id: str) -> None:
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is None:
                raise TaskNotFound(task_id)
            steps = [dict(s) for s in row.steps]
            for step in steps:
                if step["status"] in {StepState.FAILED, StepState.SKIPPED, StepState.CANCELLED}:
                    step.update(status=StepState.PENDING, error="", attempts=0)
            row.steps = steps
            row.status = TaskState.PAUSED
            row.finished_at = None

    def _running(self, task_id: str) -> bool:
        with self._lock:
            return task_id in self._runs

    def _launch(self, task_id: str) -> None:
        with self._lock:
            if task_id in self._runs:
                return
            run = _Run()
            self._runs[task_id] = run
        self._pool.submit(self._guarded, task_id, run)

    def _guarded(self, task_id: str, run: _Run) -> None:
        try:
            self._execute(task_id, run)
        except Exception as exc:  # nunca dejar una tarea «running» sin control
            logger.exception("Fallo inesperado en la tarea %s", task_id)
            try:
                self._finish(task_id, TaskState.FAILED, f"Error interno: {exc}")
            except Exception:
                logger.exception("No se pudo marcar la tarea %s como fallida", task_id)
        finally:
            with self._lock:
                self._runs.pop(task_id, None)

    # --- ejecución ----------------------------------------------------------------------------
    def _ctx(self, task_id: str | None, step_key: str, actor: str, cwd: Path) -> ExecContext:
        return ExecContext(task_id, step_key, actor, cwd, threading.Event(), 3600)

    def _execute(self, task_id: str, run: _Run) -> None:
        task = self._row(task_id)
        deadline = time.monotonic() + task["timeout_s"]
        context: dict[str, Any] = dict(task["params"].get("context") or {})
        for index, step in enumerate(task["steps"]):
            if step["status"] in {StepState.COMPLETED, StepState.SKIPPED}:
                continue
            if run.cancel.is_set():
                self._finish(task_id, TaskState.CANCELLED, "Cancelada")
                return
            if run.pause.is_set():
                self._set_status(task_id, TaskState.PAUSED)
                return
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._finish(task_id, TaskState.FAILED, "Tiempo límite de la tarea agotado")
                return
            outcome = self._run_step(task, index, step, context, run, remaining)
            self._save_context(task_id, context)
            if outcome == "waiting":
                self._set_status(task_id, TaskState.WAITING_APPROVAL)
                return
            if outcome in {"cancelled", "failed"}:
                return
        self._complete(task_id)

    def _run_step(
        self,
        task: dict[str, Any],
        index: int,
        step: dict[str, Any],
        context: dict[str, Any],
        run: _Run,
        remaining: float,
    ) -> str:
        task_id, key, actor = task["id"], step["key"], task["requested_by"]
        ctx = ExecContext(
            task_id, key, actor, Path(task["workdir"]), run.cancel, remaining, context
        )

        def track(process: SandboxedProcess | None) -> None:
            run.process = process

        ctx.on_process = track
        requested = f"{step['title']} ({step['action']})"
        attempts_allowed = 1 + int(step.get("retries", 0))
        params_raw = dict(step["params"])
        while True:
            started = time.perf_counter()
            try:
                prepared = self._assess_step(task, index, step, params_raw, ctx, requested)
            except ActionError as exc:
                return self._step_failed(task, index, step, exc, requested, "", started, run)
            if prepared is None:
                return "waiting"
            action, params, assessment, approved_by = prepared
            attempt = int(self._row(task_id)["steps"][index]["attempts"]) + 1
            self._update_step(
                task_id,
                index,
                status=StepState.RUNNING,
                attempts=attempt,
                started_at=utcnow().isoformat(),
                level=assessment.level,
                level_reason=assessment.reason,
            )

            def execute(
                a: Any = action, p: Any = params, s: Assessment = assessment
            ) -> dict[str, Any]:
                return dict(a.run(p, ctx, s))

            try:
                result = self._protected(actor, step, assessment, approved_by, execute)
            except ActionError as exc:
                diagnosis = diagnose(exc)
                if diagnosis.retry and attempt < attempts_allowed and not run.cancel.is_set():
                    self._log(
                        task_id,
                        key,
                        actor,
                        requested,
                        assessment.executed,
                        "retry",
                        assessment.level,
                        error=f"{exc} → {diagnosis.advice}",
                        duration_ms=(time.perf_counter() - started) * 1000,
                        tool=step["action"],
                    )
                    if diagnosis.kind == "port_in_use" and "port" in params_raw:
                        params_raw["port"] = "auto"  # corrección determinista
                    continue
                return self._step_failed(
                    task, index, step, exc, requested, assessment.executed, started, run
                )
            context.update(_context_from(step, result))
            return self._step_done(task, index, step, result, assessment, requested, started)

    def _assess_step(
        self,
        task: dict[str, Any],
        index: int,
        step: dict[str, Any],
        params_raw: dict[str, Any],
        ctx: ExecContext,
        requested: str,
    ) -> tuple[Any, Any, Assessment, str | None] | None:
        """Resuelve, valida y evalúa el riesgo. ``None`` = queda esperando una autorización."""
        task_id, key = task["id"], step["key"]
        params_resolved = resolve(params_raw, ctx.context)
        action, params = self.executor.parse(step["action"], params_resolved)
        assessment = action.assess(params, ctx)
        if assessment.level < 2:
            return action, params, assessment, None
        binding = _binding(task_id, key, step["action"], params_resolved)
        approved_by = self._consume_approval(task_id, key, binding)
        if approved_by is not None:
            return action, params, assessment, approved_by
        self._request_approval(task_id, step, assessment.level, assessment, binding)
        self._update_step(
            task_id,
            index,
            status=StepState.WAITING_APPROVAL,
            level=assessment.level,
            level_reason=assessment.reason,
        )
        self._log(
            task_id,
            key,
            task["requested_by"],
            requested,
            assessment.executed,
            "approval_required",
            assessment.level,
            threats=assessment.threats,
            tool=step["action"],
        )
        return None

    def _protected(
        self,
        actor: str,
        step: dict[str, Any],
        assessment: Assessment,
        approved_by: str | None,
        execute: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        """Recorrido de protección del Security Engine (permisos, aprobación, auditoría)."""
        request: GuardRequest[dict[str, Any]] = GuardRequest(
            actor=actor,
            responsible=actor,
            module="computer",
            tool=step["action"],
            operation=assessment.executed[:200],
            level=assessment.level,
            permission=assessment.permission,
            validate=lambda: None,  # ya validado: parámetros, rutas y comando
            execute=execute,
            approved_by=approved_by,
            threats=assessment.threats,
        )
        try:
            return self.security.guard.run(request).value
        except GuardDenied as exc:
            raise ActionError(str(exc), kind="denied") from exc

    def _step_done(
        self,
        task: dict[str, Any],
        index: int,
        step: dict[str, Any],
        result: dict[str, Any],
        assessment: Assessment,
        requested: str,
        started: float,
    ) -> str:
        task_id, key = task["id"], step["key"]
        duration = (time.perf_counter() - started) * 1000
        summary = self.security.secrets.redact_value(_compact(result))
        self._update_step(
            task_id,
            index,
            status=StepState.COMPLETED,
            result=summary,
            error="",
            finished_at=utcnow().isoformat(),
            duration_ms=round(duration, 1),
        )
        self._log(
            task_id,
            key,
            task["requested_by"],
            requested,
            assessment.executed,
            "ok",
            assessment.level,
            result=summary,
            duration_ms=duration,
            threats=assessment.threats or _threats_of(result),
            tool=step["action"],
        )
        return "ok"

    def _step_failed(
        self,
        task: dict[str, Any],
        index: int,
        step: dict[str, Any],
        exc: ActionError,
        requested: str,
        executed: str,
        started: float,
        run: _Run,
    ) -> str:
        task_id, key = task["id"], step["key"]
        duration = (time.perf_counter() - started) * 1000
        message = self.security.secrets.redact(str(exc))
        cancelled = exc.kind == "cancelled" or run.cancel.is_set()
        diagnosis = diagnose(exc)
        status = "cancelled" if cancelled else "denied" if exc.kind == "denied" else "failed"
        data = self.security.secrets.redact_value(_compact(exc.data)) if exc.data else None
        self._update_step(
            task_id,
            index,
            status=StepState.CANCELLED if cancelled else StepState.FAILED,
            error=message,
            result=data,
            finished_at=utcnow().isoformat(),
            duration_ms=round(duration, 1),
        )
        self._log(
            task_id,
            key,
            task["requested_by"],
            requested,
            executed,
            status,
            int(step.get("level", 1)),
            error=message,
            duration_ms=duration,
            threats=list(exc.data.get("threats") or []) if exc.data else [],
            tool=step["action"],
        )
        if cancelled:
            self._finish(task_id, TaskState.CANCELLED, "Cancelada durante la ejecución")
            return "cancelled"
        if step.get("optional"):
            return "ok"
        self._add_error(task_id, key, diagnosis.kind, message, diagnosis.advice)
        self._skip_rest(task_id, index)
        self._finish(task_id, TaskState.FAILED, f"Falló el paso {key}: {step['title']}")
        return "failed"

    # --- autorizaciones -----------------------------------------------------------------------
    def _request_approval(
        self, task_id: str, step: dict[str, Any], level: int, assessment: Any, binding: str
    ) -> None:
        with self.db.transaction() as session:
            existing = session.scalar(
                select(ComputerApproval).where(
                    ComputerApproval.task_id == task_id,
                    ComputerApproval.binding == binding,
                    ComputerApproval.status == "pending",
                )
            )
            if existing is not None:
                return
            session.add(
                ComputerApproval(
                    task_id=task_id,
                    step_key=step["key"],
                    level=level,
                    action=step["action"],
                    explanation=f"{step['title']}: {assessment.executed} — {assessment.reason}",
                    binding=binding,
                    expires_at=utcnow() + APPROVAL_TTL,
                )
            )

    def _consume_approval(self, task_id: str, step_key: str, binding: str) -> str | None:
        now = utcnow()
        with self.db.transaction() as session:
            row = session.scalar(
                select(ComputerApproval).where(
                    ComputerApproval.task_id == task_id,
                    ComputerApproval.step_key == step_key,
                    ComputerApproval.binding == binding,
                    ComputerApproval.status == "approved",
                    ComputerApproval.used.is_(False),
                )
            )
            if row is None or row.expires_at <= now:
                return None
            row.used = True
            return row.decided_by

    def _approved_pending(self, task_id: str) -> bool:
        with self.db.transaction() as session:
            return (
                session.scalar(
                    select(func.count())
                    .select_from(ComputerApproval)
                    .where(
                        ComputerApproval.task_id == task_id,
                        ComputerApproval.status == "approved",
                        ComputerApproval.used.is_(False),
                    )
                )
                or 0
            ) > 0

    def _expire_approvals(self, task_id: str, status: str) -> None:
        with self.db.transaction() as session:
            for row in session.scalars(
                select(ComputerApproval).where(
                    ComputerApproval.task_id == task_id, ComputerApproval.status == "pending"
                )
            ):
                row.status = status

    def decide(
        self,
        approval_id: str,
        *,
        actor: str,
        approve: bool,
        confirmation: str = "",
        reason: str = "",
    ) -> dict[str, Any]:
        if not is_human(actor):
            raise ApprovalForbidden(
                "Solo una persona puede autorizar o rechazar (no una IA, un agente ni CORE)"
            )
        now = utcnow()
        with self.db.transaction() as session:
            row = session.get(ComputerApproval, approval_id)
            if row is None:
                raise TaskNotFound(f"No existe la autorización {approval_id}")
            if row.status != "pending":
                raise ComputerError(f"La autorización ya está {row.status}")
            if row.expires_at <= now:
                row.status = "expired"
                raise ComputerError("La autorización ha caducado")
            expected = f"CONFIRMO {row.action}"
            if approve and row.level >= 3 and confirmation.strip() != expected:
                raise ComputerError(f"Acción irreversible: escribe exactamente «{expected}»")
            row.status = "approved" if approve else "rejected"
            row.decided_at, row.decided_by, row.reason = now, actor, reason[:300]
            task_id, step_key, level = row.task_id, row.step_key, row.level
        self.security.audit.record(
            "approval",
            actor,
            result="approved" if approve else "rejected",
            module="computer",
            operation=f"{step_key} de la tarea {task_id}",
            permission="EXECUTE",
            tool="computer.approval",
            details={"level": level, "approval": approval_id},
        )
        self._log(
            task_id,
            step_key,
            actor,
            "Decisión de autorización",
            "aprobada" if approve else "rechazada",
            "ok",
            level,
            tool="approval",
        )
        if approve:
            self.start(task_id, actor=actor)
        else:
            self._reject_step(task_id, step_key, actor)
        return self.get(task_id)

    def _reject_step(self, task_id: str, step_key: str, actor: str) -> None:
        task = self._row(task_id)
        index = next(i for i, s in enumerate(task["steps"]) if s["key"] == step_key)
        step = task["steps"][index]
        self._update_step(
            task_id, index, status=StepState.SKIPPED, error=f"Autorización rechazada por {actor}"
        )
        if step.get("optional"):
            self._set_status(task_id, TaskState.RUNNING)
            self._launch(task_id)
            return
        self._add_error(
            task_id,
            step_key,
            "rejected",
            f"Autorización rechazada por {actor}",
            "La tarea no puede seguir sin este paso",
        )
        self._skip_rest(task_id, index)
        self._finish(task_id, TaskState.FAILED, f"Autorización rechazada en {step_key}")

    def pending_approvals(self) -> list[dict[str, Any]]:
        now = utcnow()
        with self.db.transaction() as session:
            rows = session.scalars(
                select(ComputerApproval)
                .where(ComputerApproval.status == "pending")
                .order_by(ComputerApproval.requested_at)
            ).all()
            result = []
            for row in rows:
                if row.expires_at <= now:
                    row.status = "expired"
                    continue
                result.append(_approval(row))
            return result

    # --- persistencia -------------------------------------------------------------------------
    def _row(self, task_id: str) -> dict[str, Any]:
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is None:
                raise TaskNotFound(f"No existe la tarea {task_id}")
            return {
                "id": row.id,
                "status": row.status,
                "steps": [dict(s) for s in row.steps],
                "params": dict(row.params),
                "requested_by": row.requested_by,
                "workdir": row.workdir,
                "timeout_s": row.timeout_s,
            }

    def _update_step(self, task_id: str, index: int, **fields: Any) -> None:
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is None:
                raise TaskNotFound(task_id)
            steps = [dict(s) for s in row.steps]
            steps[index].update(fields)
            row.steps = steps

    def _skip_rest(self, task_id: str, index: int) -> None:
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is None:
                return
            steps = [dict(s) for s in row.steps]
            for step in steps[index + 1 :]:
                if step["status"] in {StepState.PENDING, StepState.WAITING_APPROVAL}:
                    step["status"] = StepState.SKIPPED
            row.steps = steps

    def _save_context(self, task_id: str, context: dict[str, Any]) -> None:
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is not None:
                row.params = {**row.params, "context": _compact(context)}

    def _add_error(self, task_id: str, step: str, kind: str, message: str, advice: str) -> None:
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is not None:
                entry = {
                    "step": step,
                    "kind": kind,
                    "message": message[:2000],
                    "advice": advice,
                    "ts": utcnow().isoformat(),
                }
                row.errors = [*row.errors, entry]

    def _finish(self, task_id: str, status: TaskState, summary: str) -> None:
        task = self.get(task_id)
        result = self._result(task, summary, achieved=False)
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is None:
                return
            if TaskState(row.status) in {TaskState.COMPLETED, TaskState.CANCELLED}:
                return
            row.status, row.finished_at, row.result = status, utcnow(), result
            if status == TaskState.CANCELLED:
                steps = [dict(s) for s in row.steps]
                for step in steps:
                    if step["status"] in {
                        StepState.PENDING,
                        StepState.WAITING_APPROVAL,
                        StepState.RUNNING,
                    }:
                        step["status"] = StepState.CANCELLED
                row.steps = steps
        self.audit.append(f"computer.task.{status.value}", task["requested_by"], {"task": task_id})

    def _complete(self, task_id: str) -> None:
        task = self.get(task_id)
        failed = [s for s in task["steps"] if s["status"] == StepState.FAILED]
        summary = (
            "Todos los pasos se completaron y verificaron"
            if not failed
            else (f"Completada con {len(failed)} paso(s) opcionales fallidos")
        )
        result = self._result(task, summary, achieved=True)
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is None:
                return
            row.status, row.finished_at, row.result = TaskState.COMPLETED, utcnow(), result
        self.audit.append("computer.task.completed", task["requested_by"], {"task": task_id})

    @staticmethod
    def _result(task: dict[str, Any], summary: str, *, achieved: bool) -> dict[str, Any]:
        steps = task["steps"]
        done = [s for s in steps if s["status"] == StepState.COMPLETED]
        context = task.get("context") or {}
        verified = [f"{s['title']}: {(s.get('result') or {}).get('summary', '')}" for s in done]
        not_done = [f"{s['title']} ({s['status']})" for s in steps if s not in done]
        return {
            "summary": summary,
            "achieved": achieved,
            "steps_total": len(steps),
            "steps_completed": len(done),
            "verified": verified,
            "not_done": not_done,
            "running_url": context.get("url"),
            "process_id": context.get("process_id"),
        }

    def _log(
        self,
        task_id: str | None,
        step_key: str,
        actor: str,
        requested: str,
        executed: str,
        status: str,
        level: int,
        *,
        result: dict[str, Any] | None = None,
        error: str = "",
        duration_ms: float = 0.0,
        threats: list[dict[str, Any]] | None = None,
        tool: str = "engine",
    ) -> None:
        redact = self.security.secrets.redact
        with self.db.transaction() as session:
            session.add(
                ComputerAction(
                    task_id=task_id,
                    step_key=step_key,
                    actor=actor[:100],
                    requested=redact(requested)[:2000],
                    executed=redact(executed)[:2000],
                    tool=tool[:40],
                    level=level,
                    status=status,
                    result=result or {},
                    error=redact(error)[:4000],
                    duration_ms=round(duration_ms, 1),
                    threats=threats or [],
                )
            )
        if threats:
            self.security.audit.record(
                "threat_detected",
                actor,
                result=status,
                module="computer",
                operation=redact(executed or requested)[:200],
                tool=tool,
                severity="high",
                threats=threats,
            )

    # --- uso desde otros módulos (contrato ComputerAgent, Mission Engine, CORE) -------------------
    def wait(self, task_id: str, timeout: float = 600) -> dict[str, Any]:
        """Espera a que la tarea termine o se detenga (autorización, pausa)."""
        deadline = time.monotonic() + timeout
        while True:
            task = self.get(task_id)
            if not task["running"] and task["status"] != TaskState.PENDING:
                return task
            if time.monotonic() > deadline:
                return task
            time.sleep(0.05)

    def run_and_wait(self, data: TaskCreate, *, actor: str, timeout: float = 600) -> dict[str, Any]:
        task = self.create(data.model_copy(update={"start": True}), actor=actor)
        return self.wait(task["id"], timeout)

    def execute(self, action: ContractAction) -> ActionResult:
        """Contrato ``ComputerAgent``: una acción suelta, con las mismas reglas que una tarea.

        ``arguments`` son los parámetros de la acción; ``actor`` (opcional) es la persona
        responsable. Si la acción necesita autorización, devuelve ``ok=False`` y explica cómo
        darla: nunca se salta la aprobación.
        """
        arguments = dict(action.arguments)
        actor = str(arguments.pop("actor", "user"))
        if action.name == "task.start":  # tarea completa a partir de un objetivo, sin esperar
            try:
                task = self.create(
                    TaskCreate(objective=str(arguments.get("objective", ""))), actor=actor
                )
            except (ComputerError, ValueError) as exc:
                return ActionResult(False, error=str(exc))
            if task["status"] == TaskState.FAILED:
                return ActionResult(False, error=task["result"].get("summary", "Sin plan"))
            info = {
                "task_id": task["id"],
                "status": task["status"],
                "steps": [s["title"] for s in task["steps"]],
            }
            return ActionResult(True, output=json.dumps(info, ensure_ascii=False))
        try:
            task = self.run_and_wait(
                TaskCreate(
                    objective=f"Acción {action.name}",
                    steps=[StepSpec(title=action.name, action=action.name, params=arguments)],
                ),
                actor=actor,
            )
        except (ComputerError, ValueError) as exc:
            return ActionResult(False, error=str(exc))
        summary = json.dumps(task["result"], ensure_ascii=False)[:4000]
        if task["status"] == TaskState.COMPLETED:
            return ActionResult(True, output=summary)
        if task["status"] == TaskState.WAITING_APPROVAL:
            return ActionResult(
                False,
                output=task["id"],
                error=f"Necesita la autorización de una persona en /ordenador (tarea {task['id']})",
            )
        errors = "; ".join(e["message"][:300] for e in task["errors"]) or task["status"]
        return ActionResult(False, output=summary, error=errors)

    # --- consultas ----------------------------------------------------------------------------
    def get(self, task_id: str) -> dict[str, Any]:
        # «running» se lee ANTES que el estado: el hilo de la tarea escribe su estado final y
        # después deja de figurar como en ejecución. Leído en este orden, «running: False»
        # garantiza que el estado leído es el definitivo de esa ejecución (en el orden inverso,
        # un `wait` podía ver «running» sin ejecución y volver antes de tiempo).
        running = self._running(task_id)
        with self.db.transaction() as session:
            row = session.get(ComputerTask, task_id)
            if row is None:
                raise TaskNotFound(f"No existe la tarea {task_id}")
            data = _task(row)
        data["running"] = running
        data["approvals"] = [a for a in self.pending_approvals() if a["task_id"] == task_id]
        return data

    def list_tasks(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        query = select(ComputerTask).order_by(ComputerTask.created_at.desc()).limit(limit)
        if status:
            query = query.where(ComputerTask.status == status)
        with self._lock:  # antes de leer los estados (ver `get`)
            running = set(self._runs)
        with self.db.transaction() as session:
            rows = [_task(r, brief=True) for r in session.scalars(query)]
        for row in rows:
            row["running"] = row["id"] in running
        return rows

    def history(
        self,
        *,
        task_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        query = select(ComputerAction).order_by(ComputerAction.id.desc())
        if task_id:
            query = query.where(ComputerAction.task_id == task_id)
        if status:
            query = query.where(ComputerAction.status == status)
        with self.db.transaction() as session:
            return [_action(r) for r in session.scalars(query.limit(limit).offset(offset))]

    def status(self) -> dict[str, Any]:
        with self.db.transaction() as session:
            counts = dict(
                session.execute(
                    select(ComputerTask.status, func.count()).group_by(ComputerTask.status)
                ).all()
            )
            errors = session.scalar(
                select(func.count())
                .select_from(ComputerAction)
                .where(ComputerAction.status.in_(["failed", "denied"]))
            )
        return {
            "workspace": str(self.workspace),
            "roots": [str(r) for r in self.files.roots],
            "tasks": {str(k): int(v) for k, v in counts.items()},
            "running_tasks": len(self._runs),
            "processes_running": self.processes.running_count(),
            "pending_approvals": len(self.pending_approvals()),
            "errors_logged": int(errors or 0),
            "sandbox": self.security.sandbox.describe(),
            "applications": self.apps.describe(),
            "screen": self.screen.describe(),
            "authorized_packages": sorted(self.policy.authorized_packages),
            "actions": [a["id"] for a in self.executor.catalog()],
        }


def _compact(value: Any, depth: int = 0, limit: int = 6000) -> Any:
    """Recorta resultados grandes para guardarlos. La salida de un comando (``output``) ya viene
    limitada por ``keep_output`` y se guarda entera: quien la pidió la necesita (p. ej. las
    pruebas de STANLEY DEV)."""
    if depth > 6:
        return "…"
    if isinstance(value, str):
        if len(value) <= limit:
            return value
        return value[: limit // 4] + "\n[…]\n" + value[-(limit * 2 // 3) :]
    if isinstance(value, dict):
        return {
            str(k): _compact(v, depth + 1, 500_000 if k == "output" else limit)
            for k, v in value.items()
            if k != "content"
        }
    if isinstance(value, list):
        return [_compact(v, depth + 1) for v in value[:200]]
    return value


def _context_from(step: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Datos que un paso deja para los siguientes (``${created.id}``, ``${response}``)."""
    update: dict[str, Any] = {}
    if step["action"] == "http.request" and isinstance(result.get("body"), dict):
        if step["params"].get("method") == "POST":
            update["created"] = result["body"]
        update["response"] = result["body"]
    return update


def _threats_of(result: dict[str, Any]) -> list[dict[str, Any]]:
    threats = result.get("threats")
    if isinstance(threats, dict) and threats.get("detected"):
        return list(threats.get("threats") or [])
    return []


def _task(row: ComputerTask, *, brief: bool = False) -> dict[str, Any]:
    steps = row.steps
    done = sum(1 for s in steps if s["status"] == StepState.COMPLETED)
    data: dict[str, Any] = {
        "id": row.id,
        "objective": row.objective,
        "template": row.template,
        "status": row.status,
        "requested_by": row.requested_by,
        "progress": {
            "done": done,
            "total": len(steps),
            "percent": round(100 * done / len(steps)) if steps else 0,
        },
        "created_at": row.created_at.isoformat(),
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "result": row.result,
        "errors": row.errors,
    }
    if brief:
        current = next(
            (s["title"] for s in steps if s["status"] in {"running", "waiting_approval"}), None
        )
        data["current_step"] = current
        return data
    data.update(
        {
            "workdir": row.workdir,
            "tools": row.tools,
            "permissions": row.permissions,
            "timeout_s": row.timeout_s,
            "notes": row.params.get("notes", []),
            "context": row.params.get("context", {}),
            "steps": [
                {k: v for k, v in s.items() if k != "params" or s["action"] != "files.write"}
                | (
                    {"params": {"path": s["params"].get("path")}}
                    if s["action"] == "files.write"
                    else {}
                )
                for s in steps
            ],
        }
    )
    return data


def _approval(row: ComputerApproval) -> dict[str, Any]:
    return {
        "id": row.id,
        "task_id": row.task_id,
        "step_key": row.step_key,
        "level": row.level,
        "action": row.action,
        "explanation": row.explanation,
        "status": row.status,
        "requested_at": row.requested_at.isoformat(),
        "expires_at": row.expires_at.isoformat(),
        "confirmation_required": f"CONFIRMO {row.action}" if row.level >= 3 else None,
    }


def _action(row: ComputerAction) -> dict[str, Any]:
    return {
        "id": row.id,
        "task_id": row.task_id,
        "step_key": row.step_key,
        "ts": row.ts.isoformat(),
        "actor": row.actor,
        "requested": row.requested,
        "executed": row.executed,
        "tool": row.tool,
        "level": row.level,
        "status": row.status,
        "result": row.result,
        "error": row.error,
        "duration_ms": row.duration_ms,
        "threats": row.threats,
    }
