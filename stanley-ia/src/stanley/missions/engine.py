"""Mission Engine: misiones persistentes ejecutadas por agentes especializados.

* **Persistencia** en la base de datos del backend: misiones, tareas, dependencias, agentes,
  asignaciones, ejecuciones (intentos), eventos (historial) y autorizaciones.
* **Ejecución:** cada misión tiene un hilo coordinador; las tareas listas (dependencias
  cumplidas) se ejecutan en paralelo hasta ``max_parallel`` y, si dependen entre sí, en orden.
* **Control:** pausar (terminan las tareas en curso y no empiezan más), reanudar, cancelar
  (también detiene los procesos de pruebas o scripts en curso), reintentar tareas fallidas.
* **Límites:** duración máxima, presupuesto de tokens, intentos por tarea (sin reintentos
  infinitos), número de tareas, tiempo por tarea.
* **Recuperación:** al arrancar, las misiones que estaban en ejecución pasan a ``PAUSED``
  («interrumpida por reinicio») con sus tareas terminadas intactas; se reanudan cuando la
  persona lo indica (o automáticamente si ``auto_resume``).
* **Autorización:** nivel 1 autónomo; nivel 2 y 3 esperan a una persona (una IA no puede
  autorizar) con una explicación previa; las peticiones caducan sin ejecutarse.

Implementa el contrato ``MissionEngine`` (``submit``, ``status``, ``cancel``).
"""

from __future__ import annotations

import dataclasses
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from stanley.backend.db import Database
from stanley.backend.db.models import (
    Agent,
    Mission,
    MissionApproval,
    MissionAssignment,
    MissionEvent,
    MissionRun,
    MissionTask,
    MissionTaskDependency,
    Project,
)
from stanley.backend.services.context import RequestContext, record_activity
from stanley.contracts import MissionSpec
from stanley.contracts import MissionStatus as ContractStatus
from stanley.kernel import AuditLog, Settings
from stanley.kernel.fs import secure_dir
from stanley.missions import orchestrator, planner, store
from stanley.missions.agents import AGENTS, AgentSpec
from stanley.missions.models import (
    FINAL_MISSION,
    FINAL_TASK,
    Limits,
    MissionCreate,
    MissionInputs,
    MissionState,
    TaskState,
)
from stanley.missions.runtime import AgentRuntime, Outcome, workspace_path
from stanley.missions.tools import TOOLS, ToolContext
from stanley.missions.workspace import Workspace

# El informe y la revisión trabajan con lo que haya terminado (bien o mal): consolidan y
# verifican, y la revisión señala lo que falta. Nunca quedan bloqueados por otra tarea.
CONSOLIDATING = frozenset({"report.compose", "review.verify"})
AI_ACTORS = frozenset({"ai", "model", "stanley-ai", "core"})
APPROVAL_TTL = timedelta(hours=24)
CONTRACT_STATE = {
    "PLANNED": "draft",
    "RUNNING": "running",
    "PAUSED": "running",
    "WAITING_APPROVAL": "waiting_approval",
    "COMPLETED": "done",
    "PARTIAL": "failed",
    "FAILED": "failed",
    "CANCELLED": "failed",
}


class MissionError(ValueError):
    pass


class MissionNotFound(LookupError):
    pass


class ApprovalForbidden(PermissionError):
    pass


def _is_human(actor: str) -> bool:
    name = actor.strip().lower()
    return bool(name) and name not in AI_ACTORS and not name.startswith(("agent:", "core:"))


class MissionEngine:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        *,
        audit: AuditLog,
        router: Any = None,
        memory: Any = None,
        max_missions: int = 2,
        auto_resume: bool = False,
    ) -> None:
        self.db = db
        self.settings = settings
        self.audit = audit
        self.router = router
        self.memory = memory
        self.runtime = AgentRuntime(router, memory)
        self._pool = ThreadPoolExecutor(max_workers=max_missions, thread_name_prefix="mission")
        self._runners: dict[str, Future[None]] = {}
        self._contexts: dict[str, ToolContext] = {}
        self._lock = threading.Lock()
        self._closing = threading.Event()
        self.auto_resume = auto_resume
        self.booted = False

    # --- arranque y cierre ----------------------------------------------------------------------
    def boot(self) -> list[str]:
        """Tras las migraciones: siembra los agentes y recupera misiones interrumpidas."""
        (self.settings.workspaces_dir / "missions").mkdir(parents=True, exist_ok=True)
        secure_dir(self.settings.workspaces_dir / "missions")
        self._seed_agents()
        recovered = self._recover()
        self.booted = True
        if self.auto_resume:
            for mission_id in recovered:
                self.resume(mission_id, actor="stanley:auto_resume")
        return recovered

    def _seed_agents(self) -> None:
        with self.db.transaction() as session:
            for spec in AGENTS.values():
                row = session.get(Agent, spec.id)
                if row is None:
                    row = Agent(
                        id=spec.id, model_strategy=spec.model_strategy, model_key=spec.model_key
                    )
                    session.add(row)
                row.name, row.specialty, row.instructions = (
                    spec.name,
                    spec.specialty,
                    (spec.instructions),
                )
                row.task_type, row.tools, row.limits = (
                    spec.task_type,
                    list(spec.tools),
                    dict(spec.limits),
                )
                if row.status == "busy":
                    row.status = "available"

    def _recover(self) -> list[str]:
        """Tras un reinicio: misiones en ejecución → PAUSED; tareas en curso → PENDING.

        Devuelve las misiones interrumpidas (por una caída o por el cierre de STANLEY), no las
        que una persona pausó: solo esas se reanudan con ``auto_resume``."""
        recovered = []
        with self.db.transaction() as session:
            for mission in session.scalars(
                select(Mission).where(Mission.status == MissionState.PAUSED)
            ):
                last = session.scalars(
                    select(MissionEvent.kind)
                    .where(MissionEvent.mission_id == mission.id)
                    .order_by(MissionEvent.id.desc())
                    .limit(1)
                ).first()
                if last == "stopped":
                    recovered.append(mission.id)
            for mission in session.scalars(
                select(Mission).where(Mission.status == MissionState.RUNNING)
            ):
                interrupted = []
                for task in mission.tasks:
                    if task.status == TaskState.RUNNING:
                        task.status = TaskState.PENDING
                        interrupted.append(task.key)
                mission.status = MissionState.PAUSED
                store.event(
                    session,
                    mission.id,
                    "recovered",
                    "Misión interrumpida por un reinicio de STANLEY: se recupera en "
                    "pausa con su progreso intacto. Reanúdala para continuar.",
                    data={"interrupted_tasks": interrupted},
                )
                recovered.append(mission.id)
        return recovered

    def close(self) -> None:
        """Cierre ordenado: las misiones en curso quedan en pausa para continuar después."""
        self._closing.set()
        with self._lock:
            contexts = list(self._contexts.values())
        for ctx in contexts:
            self._kill(ctx)
        self._pool.shutdown(wait=True, cancel_futures=True)
        if not self.booted:
            return
        with self.db.transaction() as session:
            for mission in session.scalars(
                select(Mission).where(Mission.status == MissionState.RUNNING)
            ):
                mission.status = MissionState.PAUSED
                for task in mission.tasks:
                    if task.status == TaskState.RUNNING:
                        task.status = TaskState.PENDING
                store.event(
                    session,
                    mission.id,
                    "stopped",
                    "STANLEY se cerró: misión en pausa para continuar después",
                )

    @staticmethod
    def _kill(ctx: ToolContext) -> None:
        with ctx.lock:
            processes = list(ctx.processes)
        for proc in processes:
            proc.kill()

    # --- crear ----------------------------------------------------------------------------------
    def preview(self, data: MissionCreate) -> dict[str, Any]:
        return planner.plan_mission(self._normalize(data), model_planner=None).to_dict()

    def _normalize(self, data: MissionCreate) -> MissionCreate:
        paths = []
        for raw in data.inputs.paths:
            path = Path(raw).expanduser().resolve()
            if not path.exists():
                raise MissionError(f"La ruta indicada no existe: {raw}")
            paths.append(str(path))
        data_file = None
        if data.inputs.data_file:
            file = Path(data.inputs.data_file).expanduser()
            if file.is_absolute():
                if not file.is_file():
                    raise MissionError(f"El archivo de datos no existe: {data.inputs.data_file}")
                data_file = str(file.resolve())
            else:
                data_file = data.inputs.data_file  # relativo al espacio de la misión
        inputs = MissionInputs(paths=paths, data_file=data_file, text=data.inputs.text)
        return data.model_copy(update={"inputs": inputs})

    def create(
        self, data: MissionCreate, *, actor: str = "user", source: str = "api"
    ) -> dict[str, Any]:
        data = self._normalize(data)
        self._seed_agents()  # agentes registrados después del arranque (extensiones)
        try:
            plan = planner.plan_mission(data)
        except ValueError as exc:
            raise MissionError(str(exc)) from exc
        with self.db.transaction() as session:
            if data.project_id and session.get(Project, data.project_id) is None:
                raise MissionError(f"Proyecto inexistente: {data.project_id}")
            enabled = self._enabled_agents(session)
            mission = Mission(
                name=plan.name[:200],
                description=data.description,
                objective=plan.objective,
                expected_result=plan.expected_result,
                status=MissionState.PLANNED,
                priority=data.priority,
                complexity=plan.complexity,
                template=plan.template,
                risks=plan.risks,
                resources=plan.resources,
                limits=data.limits.model_dump(),
                inputs=data.inputs.model_dump(),
                project_id=data.project_id,
                created_by=actor[:100],
                source=source,
            )
            session.add(mission)
            session.flush()
            mission.workspace = str(workspace_path(self.settings.home, mission.id))
            by_key: dict[str, MissionTask] = {}
            for index, spec in enumerate(plan.tasks):
                task = MissionTask(
                    mission_id=mission.id,
                    key=spec.key,
                    position=index,
                    title=spec.title[:200],
                    objective=spec.objective,
                    expected_result=spec.expected_result,
                    agent_id=spec.agent,
                    action=spec.action,
                    params=spec.params,
                    acceptance=spec.acceptance,
                    status=TaskState.PENDING,
                    priority=spec.priority,
                    required=spec.required,
                    level=planner.level_of(spec),
                    max_attempts=data.limits.max_attempts,
                )
                session.add(task)
                by_key[spec.key] = task
            session.flush()
            for spec in plan.tasks:
                for dep in spec.depends_on:
                    session.add(
                        MissionTaskDependency(
                            task_id=by_key[spec.key].id, depends_on_id=by_key[dep].id
                        )
                    )
                agent_id, reason = orchestrator.choose_agent(
                    {"agent_id": spec.agent, "action": spec.action}, enabled
                )
                if agent_id is None:
                    by_key[spec.key].status = TaskState.BLOCKED
                    by_key[spec.key].blocked_reason = reason
                else:
                    by_key[spec.key].agent_id = agent_id
                    session.add(
                        MissionAssignment(
                            mission_id=mission.id,
                            task_id=by_key[spec.key].id,
                            agent_id=agent_id,
                            reason=reason[:300],
                        )
                    )
            store.event(
                session,
                mission.id,
                "planned",
                f"Plan «{plan.template}» con {len(plan.tasks)} tareas "
                f"({plan.complexity}); agentes: {', '.join(plan.resources['agents'])}",
                data={"risks": plan.risks, "notes": plan.notes},
            )
            record_activity(
                session,
                RequestContext(actor=f"missions:{actor}"[:100]),
                "create",
                "mission",
                mission.id,
                {"template": plan.template},
            )
            mission_id = mission.id
        self.audit.append(
            "mission.create",
            actor,
            {"id": mission_id, "template": plan.template, "tasks": len(plan.tasks)},
        )
        if data.auto_start:
            self.start(mission_id, actor=actor)
        return self.get(mission_id)

    def _enabled_agents(self, session: Session) -> dict[str, AgentSpec]:
        out = {}
        for row in session.scalars(select(Agent).where(Agent.enabled.is_(True))):
            base = AGENTS.get(row.id)
            if base is not None:
                out[row.id] = dataclasses.replace(
                    base, model_strategy=row.model_strategy, model_key=row.model_key
                )
        return out

    # --- control --------------------------------------------------------------------------------
    def _set_status(
        self, mission_id: str, allowed: set[str], new: MissionState, actor: str, message: str
    ) -> dict[str, Any]:
        with self.db.transaction() as session:
            mission = session.get(Mission, mission_id)
            if mission is None:
                raise MissionNotFound(f"Misión no encontrada: {mission_id}")
            if mission.status not in allowed:
                raise MissionError(f"No se puede pasar de {mission.status} a {new}")
            mission.status = new
            store.event(session, mission_id, new.lower(), f"{message} (por {actor})")
        self.audit.append(f"mission.{new.lower()}", actor, {"id": mission_id})
        return self.get(mission_id)

    def start(self, mission_id: str, *, actor: str = "user") -> dict[str, Any]:
        result = self._set_status(
            mission_id, {MissionState.PLANNED}, MissionState.RUNNING, actor, "Misión iniciada"
        )
        self._launch(mission_id)
        return result

    def resume(self, mission_id: str, *, actor: str = "user") -> dict[str, Any]:
        result = self._set_status(
            mission_id,
            {MissionState.PAUSED, MissionState.WAITING_APPROVAL},
            MissionState.RUNNING,
            actor,
            "Misión reanudada",
        )
        self._launch(mission_id)
        return result

    def pause(self, mission_id: str, *, actor: str = "user") -> dict[str, Any]:
        return self._set_status(
            mission_id,
            {MissionState.RUNNING, MissionState.WAITING_APPROVAL},
            MissionState.PAUSED,
            actor,
            "Pausa solicitada: terminan las tareas en curso y no empiezan más",
        )

    def cancel_mission(self, mission_id: str, *, actor: str = "user") -> dict[str, Any]:
        active = {s.value for s in MissionState} - {s.value for s in FINAL_MISSION}
        result = self._set_status(
            mission_id, active, MissionState.CANCELLED, actor, "Misión cancelada"
        )
        with self._lock:
            ctx = self._contexts.get(mission_id)
        if ctx is not None:
            self._kill(ctx)
        if not self._running(mission_id):
            self._cancel_pending(mission_id)
        return self.get(mission_id) if result else result

    def _cancel_pending(self, mission_id: str) -> None:
        with self.db.transaction() as session:
            mission = session.get(Mission, mission_id)
            assert mission is not None  # noqa: S101
            for task in mission.tasks:
                if task.status not in FINAL_TASK:
                    task.status = TaskState.CANCELLED
            mission.finished_at = mission.finished_at or store.now()

    def retry_task(self, mission_id: str, task_key: str, *, actor: str = "user") -> dict[str, Any]:
        """Reintento manual (persona): la tarea y las bloqueadas por ella vuelven a PENDING."""
        with self.db.transaction() as session:
            mission = session.get(Mission, mission_id)
            if mission is None:
                raise MissionNotFound(f"Misión no encontrada: {mission_id}")
            if mission.status in {MissionState.RUNNING, MissionState.CANCELLED}:
                raise MissionError(f"No se puede reintentar con la misión en {mission.status}")
            tasks = {t.key: t for t in mission.tasks}
            task = tasks.get(task_key)
            retryable = {TaskState.FAILED, TaskState.BLOCKED, TaskState.REJECTED}
            if task is None or task.status not in retryable:
                raise MissionError(f"La tarea {task_key} no está fallida ni bloqueada")
            deps = store.deps_by_task(session, mission_id)
            reopened = self._reopen(task, tasks, deps)
            mission.status = MissionState.RUNNING
            mission.finished_at = None
            store.event(
                session,
                mission_id,
                "retry",
                f"Reintento manual de {task_key} por {actor}; reabiertas: {', '.join(reopened)}",
                task=task_key,
            )
        self._launch(mission_id)
        return self.get(mission_id)

    @staticmethod
    def _reopen(
        task: MissionTask, tasks: dict[str, MissionTask], deps: dict[str, list[str]]
    ) -> list[str]:
        reopened = [task.key]
        task.status, task.attempts, task.error, task.blocked_reason = TaskState.PENDING, 0, "", ""
        changed = True
        while changed:
            changed = False
            for other in tasks.values():
                blocked = other.status in {TaskState.BLOCKED, TaskState.SKIPPED}
                # el informe y la revisión se rehacen: si no, quedarían desactualizados
                stale = other.action in CONSOLIDATING and other.status in FINAL_TASK
                if (
                    (blocked or stale)
                    and set(deps.get(other.id, [])) & set(reopened)
                    and (other.key not in reopened)
                ):
                    other.status, other.blocked_reason = TaskState.PENDING, ""
                    other.attempts, other.error = 0, ""
                    reopened.append(other.key)
                    changed = True
        return reopened

    # --- autorizaciones -------------------------------------------------------------------------
    def decide(
        self,
        approval_id: str,
        *,
        actor: str,
        approve: bool,
        confirmation: str = "",
        reason: str = "",
    ) -> dict[str, Any]:
        if not _is_human(actor):
            raise ApprovalForbidden(
                "Solo una persona puede autorizar o rechazar (no una IA, CORE ni un agente)"
            )
        with self.db.transaction() as session:
            approval = session.get(MissionApproval, approval_id)
            if approval is None:
                raise MissionNotFound(f"Autorización no encontrada: {approval_id}")
            if approval.status != "pending":
                raise MissionError(f"La autorización ya está {approval.status}")
            if (
                approve
                and approval.level >= 3
                and confirmation.strip() != (f"CONFIRMO {approval.action}")
            ):
                raise MissionError(f"Nivel 3: escribe exactamente «CONFIRMO {approval.action}»")
            approval.status = "approved" if approve else "rejected"
            approval.decided_at, approval.decided_by = store.now(), actor[:100]
            approval.reason = reason[:300]
            store.event(
                session,
                approval.mission_id,
                "approved" if approve else "rejected",
                f"{approval.action} {'autorizado' if approve else 'rechazado'} por {actor}",
                data={"approval": approval_id},
            )
            mission = session.get(Mission, approval.mission_id)
            assert mission is not None  # noqa: S101
            resume = mission.status == MissionState.WAITING_APPROVAL
            if resume:
                mission.status = MissionState.RUNNING
            mission_id = mission.id
        self.audit.append("mission.approval", actor, {"id": approval_id, "approved": approve})
        if resume:
            self._launch(mission_id)
        return self.get(mission_id)

    def _approval_gate(
        self,
        session: Session,
        mission: Mission,
        task: MissionTask,
        tasks: dict[str, dict[str, Any]],
    ) -> str:
        """'go' (puede ejecutarse), 'wait' (esperando a una persona) o 'rejected'."""
        if task.level < 2:
            return "go"
        bind = orchestrator.binding(mission.id, task.key, task.action, task.params)
        approvals = session.scalars(
            select(MissionApproval).where(
                MissionApproval.task_id == task.id,
                MissionApproval.binding == bind,
                MissionApproval.used.is_(False),
            )
        ).all()
        for approval in approvals:
            expires = approval.expires_at
            if approval.status == "pending" and expires <= store.now():
                approval.status = "expired"
                store.event(
                    session,
                    mission.id,
                    "expired",
                    "Autorización caducada sin "
                    "respuesta: no se ejecuta (el silencio no es consentimiento)",
                    task=task.key,
                )
            if approval.status == "approved":
                approval.used = True
                return "go"
            if approval.status in {"rejected", "expired"}:
                return "rejected"
            if approval.status == "pending":
                return "wait"
        session.add(
            MissionApproval(
                mission_id=mission.id,
                task_id=task.id,
                level=task.level,
                action=task.action,
                explanation=orchestrator.explanation(tasks[task.key], store.mission_dict(mission)),
                params=task.params,
                binding=bind,
                expires_at=store.now() + APPROVAL_TTL,
            )
        )
        store.event(
            session,
            mission.id,
            "approval_requested",
            f"{task.key} requiere autorización ({task.action}, nivel {task.level})",
            task=task.key,
        )
        return "wait"

    # --- ejecución ------------------------------------------------------------------------------
    def _running(self, mission_id: str) -> bool:
        with self._lock:
            future = self._runners.get(mission_id)
        return future is not None and not future.done()

    def _launch(self, mission_id: str) -> None:
        if self._closing.is_set():
            return
        with self._lock:
            future = self._runners.get(mission_id)
            if future is not None and not future.done():
                return
            self._runners[mission_id] = self._pool.submit(self._run_guarded, mission_id)

    def _run_guarded(self, mission_id: str) -> None:
        try:
            self._run(mission_id)
        except Exception as exc:  # nunca dejar una misión en RUNNING por un error interno
            with self.db.transaction() as session:
                mission = session.get(Mission, mission_id)
                if mission is not None:
                    mission.status = MissionState.FAILED
                    mission.error = f"Error interno del coordinador: {exc}"[:2000]
                    store.event(session, mission_id, "internal_error", mission.error)
            raise

    def _context(self, mission: Mission) -> ToolContext:
        inputs = mission.inputs or {}
        readable = [Path(p) for p in inputs.get("paths", [])]
        data_file = inputs.get("data_file")
        if data_file and Path(data_file).is_absolute():
            readable.append(Path(data_file))
        workspace = Workspace(
            Path(mission.workspace), readable=readable, stanley_home=self.settings.home
        )
        workspace.ensure()
        limits = Limits.model_validate(mission.limits)
        return ToolContext(mission.id, workspace, self.memory, limits.task_timeout_s)

    def _run(self, mission_id: str) -> None:
        with self.db.transaction() as session:
            mission = session.get(Mission, mission_id)
            assert mission is not None  # noqa: S101
            limits = Limits.model_validate(mission.limits)
            ctx = self._context(mission)
            mission.started_at = mission.started_at or store.now()
            base_seconds = mission.run_seconds
        with self._lock:
            self._contexts[mission_id] = ctx
        segment = time.monotonic()
        running: dict[Future[Outcome], str] = {}
        try:
            with ThreadPoolExecutor(
                max_workers=limits.max_parallel, thread_name_prefix="task"
            ) as pool:
                while True:
                    elapsed = base_seconds + time.monotonic() - segment
                    if not self._tick(mission_id, pool, running, ctx, limits, elapsed):
                        break
                    if running:
                        done, _ = wait(list(running), timeout=0.2, return_when=FIRST_COMPLETED)
                        for future in done:
                            self._record(mission_id, running.pop(future), future, limits)
                    else:
                        time.sleep(0.02)
                for future in list(running):  # pausa, cancelación o cierre: terminan las suyas
                    self._record(mission_id, running.pop(future), future, limits)
        finally:
            with self._lock:
                self._contexts.pop(mission_id, None)
            with self.db.transaction() as session:
                mission = session.get(Mission, mission_id)
                if mission is not None:
                    mission.run_seconds = base_seconds + time.monotonic() - segment
            self._after_run(mission_id)

    def _after_run(self, mission_id: str) -> None:
        with self.db.transaction() as session:
            mission = session.get(Mission, mission_id)
            status = mission.status if mission else None
        if status == MissionState.CANCELLED:
            self._cancel_pending(mission_id)

    def _tick(
        self,
        mission_id: str,
        pool: ThreadPoolExecutor,
        running: dict[Future[Outcome], str],
        ctx: ToolContext,
        limits: Limits,
        elapsed: float,
    ) -> bool:
        """Un paso del coordinador. Devuelve False cuando el bucle debe terminar."""
        with self.db.transaction() as session:
            mission = session.get(Mission, mission_id)
            assert mission is not None  # noqa: S101
            if self._closing.is_set() or mission.status != MissionState.RUNNING:
                return False
            if elapsed > limits.max_duration_s:
                self._kill(ctx)
                self._finish(
                    session,
                    mission,
                    MissionState.FAILED,
                    f"Límite de tiempo de la misión superado ({limits.max_duration_s:g} s)",
                )
                return False
            tasks = store.load_tasks(session, mission_id)
            rows = {t.key: t for t in mission.tasks}
            before = self._snapshot(rows)
            self._propagate(session, mission, rows, tasks)
            approved_now = self._approvals_update(session, mission, rows, tasks)
            tasks = store.load_tasks(session, mission_id)
            busy = set(running.values())
            ready = [
                t
                for t in rows.values()
                if t.status == TaskState.PENDING
                and t.key not in busy
                and self._deps_ok(tasks, t.key)
            ]
            ready.sort(key=lambda t: (-t.priority, t.position))
            enabled = self._enabled_agents(session)
            for task in ready:
                if len(running) >= limits.max_parallel:
                    break
                gate = (
                    "go"
                    if task.key in approved_now
                    else self._approval_gate(session, mission, task, tasks)
                )
                if gate == "wait":
                    task.status = TaskState.WAITING_APPROVAL
                    continue
                if gate == "rejected":
                    task.status = TaskState.REJECTED
                    task.blocked_reason = "Autorización rechazada o caducada"
                    continue
                running[self._dispatch(session, mission, task, tasks, enabled, ctx, pool)] = (
                    task.key
                )
            if running:
                return True
            if before != self._snapshot(rows):
                return True  # hubo cambios (bloqueos, rechazos): otra vuelta los propaga
            if any(t.status == TaskState.WAITING_APPROVAL for t in rows.values()):
                mission.status = MissionState.WAITING_APPROVAL
                store.event(
                    session,
                    mission_id,
                    "waiting_approval",
                    "Misión a la espera de autorización: revisa las peticiones",
                )
                return False
            self._finalize(session, mission)
            return False

    @staticmethod
    def _snapshot(rows: dict[str, MissionTask]) -> dict[str, str]:
        return {key: str(task.status) for key, task in rows.items()}

    @staticmethod
    def _deps_ok(tasks: dict[str, dict[str, Any]], key: str) -> bool:
        if tasks[key]["action"] in CONSOLIDATING:  # informe y revisión: con lo que haya
            return all(tasks[d]["status"] in FINAL_TASK for d in tasks[key]["depends_on"])
        for dep in tasks[key]["depends_on"]:
            other = tasks[dep]
            if other["status"] == TaskState.COMPLETED:
                continue
            if not other["required"] and other["status"] in FINAL_TASK:
                continue  # una tarea opcional terminada sin éxito no bloquea
            return False
        return True

    def _propagate(
        self,
        session: Session,
        mission: Mission,
        rows: dict[str, MissionTask],
        tasks: dict[str, dict[str, Any]],
    ) -> None:
        """Tareas cuya dependencia obligatoria falló: bloqueadas (u omitidas si son opcionales)."""
        bad = {
            TaskState.FAILED,
            TaskState.BLOCKED,
            TaskState.REJECTED,
            TaskState.CANCELLED,
            TaskState.SKIPPED,
        }
        for key, task in rows.items():
            if task.status != TaskState.PENDING or task.action in CONSOLIDATING:
                continue
            broken = [
                d for d in tasks[key]["depends_on"] if rows[d].status in bad and rows[d].required
            ]
            if broken:
                task.status = TaskState.BLOCKED if task.required else TaskState.SKIPPED
                task.blocked_reason = f"Dependencia sin completar: {', '.join(broken)}"
                tasks[key]["status"] = task.status
                store.event(session, mission.id, "blocked", task.blocked_reason, task=key)

    def _approvals_update(
        self,
        session: Session,
        mission: Mission,
        rows: dict[str, MissionTask],
        tasks: dict[str, dict[str, Any]],
    ) -> set[str]:
        """Tareas en espera cuya autorización ya se decidió. Devuelve las aprobadas ahora (su
        autorización de un solo uso queda consumida y se ejecutan en esta vuelta)."""
        approved: set[str] = set()
        for task in rows.values():
            if task.status != TaskState.WAITING_APPROVAL:
                continue
            gate = self._approval_gate(session, mission, task, tasks)
            if gate == "go":
                task.status = TaskState.PENDING
                tasks[task.key]["status"] = TaskState.PENDING
                approved.add(task.key)
            elif gate == "rejected":
                task.status = TaskState.REJECTED
                task.blocked_reason = "Autorización rechazada o caducada"
        return approved

    def _dispatch(
        self,
        session: Session,
        mission: Mission,
        task: MissionTask,
        tasks: dict[str, dict[str, Any]],
        enabled: dict[str, AgentSpec],
        ctx: ToolContext,
        pool: ThreadPoolExecutor,
    ) -> Future[Outcome]:
        task.status = TaskState.RUNNING
        task.attempts += 1
        task.started_at = store.now()
        agent = enabled.get(task.agent_id or "")
        if agent is not None:
            row = session.get(Agent, agent.id)
            if row is not None:
                row.status = "busy"
        store.event(
            session,
            mission.id,
            "task_started",
            f"{task.key} «{task.title}» → {task.agent_id} (intento {task.attempts})",
            task=task.key,
        )
        snapshot = store.mission_dict(mission)
        current = {**tasks, task.key: {**tasks[task.key], "status": TaskState.RUNNING}}
        tokens_left = max(
            Limits.model_validate(mission.limits).token_budget - mission.tokens_used, 0
        )
        return pool.submit(
            self.runtime.execute, agent, current[task.key], snapshot, ctx, current, tokens_left
        )

    def _record(self, mission_id: str, key: str, future: Future[Outcome], limits: Limits) -> None:
        try:
            outcome = future.result()
        except Exception as exc:  # error inesperado de una herramienta
            outcome = Outcome("FAILED", error=f"{type(exc).__name__}: {exc}", error_kind="internal")
        with self.db.transaction() as session:
            mission = session.get(Mission, mission_id)
            assert mission is not None  # noqa: S101
            task = next(t for t in mission.tasks if t.key == key)
            finished = store.now()
            task.finished_at = finished
            started = task.started_at or finished
            task.duration_ms = round((finished - started).total_seconds() * 1000, 1)
            task.tokens += outcome.tokens
            if outcome.model:
                task.model_used = outcome.model
                mission.models_used = sorted({*mission.models_used, outcome.model})
            mission.tokens_used += outcome.tokens
            if outcome.cost_usd:
                mission.cost_usd = round((mission.cost_usd or 0) + outcome.cost_usd, 8)
            session.add(
                MissionRun(
                    mission_id=mission_id,
                    task_id=task.id,
                    agent_id=task.agent_id,
                    attempt=task.attempts,
                    status=outcome.status,
                    started_at=started,
                    finished_at=finished,
                    duration_ms=task.duration_ms,
                    model_used=outcome.model,
                    tokens=outcome.tokens,
                    error_kind=outcome.error_kind,
                    error=outcome.error[:4000],
                    output_excerpt=outcome.output[:1000],
                )
            )
            self._apply_outcome(session, mission, task, outcome, limits)
            agent = session.get(Agent, task.agent_id) if task.agent_id else None
            if agent is not None:
                agent.status = "available"
                if outcome.model:
                    agent.last_model_used = outcome.model
                if task.status == TaskState.COMPLETED:
                    agent.tasks_completed += 1
                elif task.status == TaskState.FAILED:
                    agent.tasks_failed += 1

    def _apply_outcome(
        self,
        session: Session,
        mission: Mission,
        task: MissionTask,
        outcome: Outcome,
        limits: Limits,
    ) -> None:
        from stanley.missions.review import check_acceptance

        if outcome.status == "COMPLETED":
            task.output = outcome.output[:50_000]
            task.result = outcome.result()
            tasks = store.load_tasks(session, mission.id)
            tasks[task.key] = {
                **tasks[task.key],
                "output": task.output,
                "result": task.result,
                "status": "COMPLETED",
            }
            checks = check_acceptance(tasks[task.key], tasks, Path(mission.workspace))
            task.review = {"self_check": checks}
            failed = [c for c in checks if not c["passed"]]
            if failed and task.action != "review.verify":
                outcome = Outcome(
                    "FAILED",
                    error="No cumple sus criterios de aceptación: "
                    + "; ".join(c["detail"] for c in failed),
                    error_kind="acceptance",
                )
            else:
                task.status, task.error = TaskState.COMPLETED, ""
                store.event(
                    session,
                    mission.id,
                    "task_completed",
                    f"{task.key} completada: {outcome.output.splitlines()[0][:200]}",
                    task=task.key,
                )
                return
        if outcome.status == "BLOCKED":
            task.status, task.blocked_reason = TaskState.BLOCKED, outcome.error
            store.event(
                session, mission.id, "task_blocked", f"{task.key}: {outcome.error}", task=task.key
            )
            return
        task.error = outcome.error[:4000]
        attempts_left = task.attempts < min(task.max_attempts, limits.max_attempts)
        if outcome.retryable and attempts_left and not self._closing.is_set():
            task.status = TaskState.PENDING
            store.event(
                session,
                mission.id,
                "retry",
                f"{task.key} falló ({outcome.error[:150]}); reintento "
                f"{task.attempts + 1} de {task.max_attempts}",
                task=task.key,
            )
        else:
            task.status = TaskState.FAILED
            why = "sin más intentos" if outcome.retryable else "error no recuperable"
            store.event(
                session,
                mission.id,
                "task_failed",
                f"{task.key} falló ({why}): {outcome.error[:300]}",
                task=task.key,
            )

    def _finalize(self, session: Session, mission: Mission) -> None:
        tasks = store.load_tasks(session, mission.id)
        summary = orchestrator.consolidate(store.mission_dict(mission), tasks)
        required = [t for t in tasks.values() if t["required"]]
        review = summary["review"]
        if any(t["status"] == TaskState.FAILED for t in required):
            state, error = MissionState.FAILED, "Una o más tareas obligatorias fallaron"
        elif all(t["status"] == TaskState.COMPLETED for t in required) and not (
            review and not review["approved"]
        ):
            state, error = MissionState.COMPLETED, ""
        elif review and not review["approved"]:
            state, error = MissionState.PARTIAL, "La revisión independiente encontró problemas"
        else:
            state, error = MissionState.PARTIAL, "Hay tareas bloqueadas, rechazadas u omitidas"
        workspace = Path(mission.workspace)
        (workspace / "informes").mkdir(parents=True, exist_ok=True)
        (workspace / "informes" / "resultado-final.md").write_text(
            f"# Resultado: {mission.name}\n\nEstado: {state}\n\n{summary['text']}\n",
            encoding="utf-8",
        )
        mission.result, mission.result_data = summary["text"], summary
        self._finish(session, mission, state, error)
        self._remember(mission, tasks, state)

    def _finish(self, session: Session, mission: Mission, state: MissionState, error: str) -> None:
        mission.status = state
        mission.error = error
        mission.finished_at = store.now()
        if state == MissionState.FAILED:
            for task in mission.tasks:
                if task.status in {TaskState.PENDING, TaskState.WAITING_APPROVAL}:
                    task.status = TaskState.CANCELLED
        store.event(session, mission.id, "finished", f"Misión {state}: {error or 'completada'}")
        record_activity(
            session,
            RequestContext(actor="missions:engine"),
            "finish",
            "mission",
            mission.id,
            {"status": state.value},
        )
        self.audit.append(
            "mission.finish",
            "missions",
            {"id": mission.id, "status": state.value, "tokens": mission.tokens_used},
        )

    def _remember(
        self, mission: Mission, tasks: dict[str, dict[str, Any]], state: MissionState
    ) -> None:
        """Continuidad entre misiones: experiencia compartida + notas privadas de cada agente."""
        if self.memory is None:
            return
        try:
            self.memory.record_mission(
                mission_id=mission.id,
                instruction=mission.objective,
                status="COMPLETED" if state == MissionState.COMPLETED else "FAILED",
                summary=mission.result[:600],
                session_id=f"mission:{mission.id}"[:64],
            )
            if hasattr(self.memory, "record_agent_note"):
                for task in tasks.values():
                    if task["status"] == TaskState.COMPLETED and task["action"] not in {
                        "memory.search",
                        "report.compose",
                        "review.verify",
                    }:
                        self.memory.record_agent_note(
                            agent_id=task["agent_id"],
                            mission_id=mission.id,
                            content=f"{task['title']}: {task['output'].splitlines()[0][:400]}",
                            shared=False,
                        )
        except Exception:  # la memoria nunca hace fallar una misión  # noqa: S110
            pass

    # --- consultas ------------------------------------------------------------------------------
    def get(self, mission_id: str) -> dict[str, Any]:
        with self.db.transaction() as session:
            mission = session.get(Mission, mission_id)
            if mission is None:
                raise MissionNotFound(f"Misión no encontrada: {mission_id}")
            data = store.mission_dict(mission)
            data["tasks"] = list(store.load_tasks(session, mission_id).values())
            data["assignments"] = [
                {
                    "task_id": a.task_id,
                    "agent_id": a.agent_id,
                    "reason": a.reason,
                    "assigned_at": store.iso(a.assigned_at),
                }
                for a in session.scalars(
                    select(MissionAssignment).where(MissionAssignment.mission_id == mission_id)
                )
            ]
            data["agents"] = sorted({t["agent_id"] for t in data["tasks"] if t["agent_id"]})
            data["approvals"] = [
                store.approval_dict(a)
                for a in session.scalars(
                    select(MissionApproval)
                    .where(MissionApproval.mission_id == mission_id)
                    .order_by(MissionApproval.requested_at)
                )
            ]
            done = sum(1 for t in data["tasks"] if t["status"] in FINAL_TASK)
            data["progress"] = {
                "done": done,
                "total": len(data["tasks"]),
                "pct": round(100 * done / max(len(data["tasks"]), 1)),
            }
            data["running"] = self._running(mission_id)
            return data

    def list_missions(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self.db.transaction() as session:
            query = select(Mission).order_by(Mission.created_at.desc()).limit(min(limit, 200))
            if status:
                query = query.where(Mission.status == status)
            out = []
            for mission in session.scalars(query):
                item = store.mission_dict(mission)
                total = len(mission.tasks)
                done = sum(1 for t in mission.tasks if t.status in FINAL_TASK)
                item["progress"] = {
                    "done": done,
                    "total": total,
                    "pct": round(100 * done / max(total, 1)),
                }
                out.append(item)
            return out

    def history(self, mission_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as session:
            return [
                {
                    "ts": store.iso(e.ts),
                    "kind": e.kind,
                    "task": e.task_key,
                    "message": e.message,
                    "data": e.data,
                }
                for e in session.scalars(
                    select(MissionEvent)
                    .where(MissionEvent.mission_id == mission_id)
                    .order_by(MissionEvent.id)
                )
            ]

    def runs(self, mission_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as session:
            keys = {
                t.id: t.key
                for t in session.scalars(
                    select(MissionTask).where(MissionTask.mission_id == mission_id)
                )
            }
            return [
                {
                    "task": keys.get(r.task_id),
                    "agent": r.agent_id,
                    "attempt": r.attempt,
                    "status": r.status,
                    "started_at": store.iso(r.started_at),
                    "finished_at": store.iso(r.finished_at),
                    "duration_ms": r.duration_ms,
                    "model": r.model_used,
                    "tokens": r.tokens,
                    "error_kind": r.error_kind,
                    "error": r.error,
                    "output": r.output_excerpt,
                }
                for r in session.scalars(
                    select(MissionRun)
                    .where(MissionRun.mission_id == mission_id)
                    .order_by(MissionRun.id)
                )
            ]

    def report(self, mission_id: str) -> str:
        mission = self.get(mission_id)
        path = Path(mission["workspace"]) / "informes" / "resultado-final.md"
        if not path.is_file():
            raise MissionNotFound("La misión todavía no tiene resultado final")
        return path.read_text(encoding="utf-8")

    def pending_approvals(self) -> list[dict[str, Any]]:
        with self.db.transaction() as session:
            return [
                store.approval_dict(a)
                for a in session.scalars(
                    select(MissionApproval)
                    .where(MissionApproval.status == "pending")
                    .order_by(MissionApproval.requested_at)
                )
            ]

    def agents(self) -> list[dict[str, Any]]:
        with self.db.transaction() as session:
            out = []
            for row in session.scalars(select(Agent).order_by(Agent.id)):
                current = session.execute(
                    select(MissionTask.key, MissionTask.title, Mission.id, Mission.name)
                    .join(Mission, Mission.id == MissionTask.mission_id)
                    .where(
                        MissionTask.agent_id == row.id,
                        MissionTask.status.in_(
                            [TaskState.RUNNING, TaskState.PENDING, TaskState.WAITING_APPROVAL]
                        ),
                        Mission.status.notin_([s.value for s in FINAL_MISSION]),
                    )
                ).all()
                working = any(
                    True
                    for _ in session.scalars(
                        select(MissionTask.id).where(
                            MissionTask.agent_id == row.id, MissionTask.status == TaskState.RUNNING
                        )
                    )
                )
                out.append(
                    {
                        "id": row.id,
                        "name": row.name,
                        "specialty": row.specialty,
                        "instructions": row.instructions,
                        "task_type": row.task_type,
                        "model_strategy": row.model_strategy,
                        "model_key": row.model_key,
                        "last_model_used": row.last_model_used,
                        "model_available": self._model_available(row.task_type),
                        "tools": [
                            {"id": t, "level": TOOLS[t].level} for t in row.tools if t in TOOLS
                        ],
                        "limits": row.limits,
                        "enabled": row.enabled,
                        "status": "disabled"
                        if not row.enabled
                        else ("working" if working else "available"),
                        "tasks_completed": row.tasks_completed,
                        "tasks_failed": row.tasks_failed,
                        "assigned": [
                            {"task": k, "title": t, "mission_id": i, "mission": n}
                            for k, t, i, n in current
                        ],
                        "private_memory_tag": f"agent:{row.id}",
                    }
                )
            return out

    def _model_available(self, task_type: str) -> bool:
        if self.router is None:
            return False
        try:
            return task_type in self.router.capabilities()
        except Exception:
            return False

    def update_agent(
        self,
        agent_id: str,
        *,
        enabled: bool | None = None,
        model_key: str | None = None,
        model_strategy: str | None = None,
        clear_model: bool = False,
    ) -> dict[str, Any]:
        with self.db.transaction() as session:
            row = session.get(Agent, agent_id)
            if row is None:
                raise MissionNotFound(f"Agente no encontrado: {agent_id}")
            if enabled is not None:
                row.enabled = enabled
            if model_strategy is not None:
                row.model_strategy = model_strategy
            if model_key is not None or clear_model:
                row.model_key = None if clear_model else model_key
        return next(a for a in self.agents() if a["id"] == agent_id)

    def monitor(self) -> dict[str, Any]:
        with self.db.transaction() as session:
            by_status = dict(
                session.execute(
                    select(Mission.status, func.count(Mission.id)).group_by(Mission.status)
                ).all()
            )
            active = [
                store.mission_dict(m)
                for m in session.scalars(
                    select(Mission).where(
                        Mission.status.in_(
                            [
                                MissionState.RUNNING,
                                MissionState.PAUSED,
                                MissionState.WAITING_APPROVAL,
                            ]
                        )
                    )
                )
            ]
            pending = session.execute(
                select(
                    MissionTask.key,
                    MissionTask.title,
                    MissionTask.status,
                    MissionTask.agent_id,
                    Mission.id,
                    Mission.name,
                )
                .join(Mission, Mission.id == MissionTask.mission_id)
                .where(
                    MissionTask.status.in_(
                        [TaskState.PENDING, TaskState.RUNNING, TaskState.WAITING_APPROVAL]
                    ),
                    Mission.status.notin_([s.value for s in FINAL_MISSION]),
                )
            ).all()
            errors = session.execute(
                select(
                    MissionRun.mission_id,
                    MissionRun.agent_id,
                    MissionRun.error_kind,
                    MissionRun.error,
                    MissionRun.finished_at,
                )
                .where(MissionRun.status.in_(["FAILED", "BLOCKED"]))
                .order_by(MissionRun.id.desc())
                .limit(20)
            ).all()
            tokens = session.scalar(select(func.coalesce(func.sum(Mission.tokens_used), 0)))
            models = sorted(
                {m for (ms,) in session.execute(select(Mission.models_used)) for m in ms or []}
            )
            partial = session.execute(
                select(MissionTask.key, MissionTask.title, MissionTask.output, Mission.name)
                .join(Mission, Mission.id == MissionTask.mission_id)
                .where(
                    MissionTask.status == TaskState.COMPLETED,
                    Mission.status.in_(
                        [MissionState.RUNNING, MissionState.PAUSED, MissionState.WAITING_APPROVAL]
                    ),
                )
            ).all()
        agents = self.agents()
        return {
            "missions": {
                "by_status": by_status,
                "active": [{**m, "running": self._running(m["id"])} for m in active],
            },
            "pending_tasks": [
                {"task": k, "title": t, "status": s, "agent": a, "mission_id": i, "mission": n}
                for k, t, s, a, i, n in pending
            ],
            "agents_working": [a["id"] for a in agents if a["status"] == "working"],
            "agents_available": [a["id"] for a in agents if a["status"] == "available"],
            "errors": [
                {"mission_id": m, "agent": a, "kind": k, "error": e[:300], "at": store.iso(f)}
                for m, a, k, e, f in errors
            ],
            "tokens_used": int(tokens or 0),
            "models_used": models,
            "partial_results": [
                {"task": k, "title": t, "output": o[:300], "mission": n} for k, t, o, n in partial
            ],
            "pending_approvals": len(self.pending_approvals()),
        }

    def wait(self, mission_id: str, timeout: float = 30) -> dict[str, Any]:
        """Espera a que el coordinador de la misión termine su recorrido actual."""
        with self._lock:
            future = self._runners.get(mission_id)
        if future is not None:
            future.result(timeout=timeout)
        return self.get(mission_id)

    # --- contrato MissionEngine -----------------------------------------------------------------
    def submit(self, spec: MissionSpec) -> str:
        inputs = planner.parse_inputs(spec.goal)
        data = MissionCreate(
            objective=spec.goal,
            name=spec.title,
            inputs=MissionInputs(**inputs),
            project_id=spec.project_id,
        )
        return str(self.create(data, actor="core", source="contract")["id"])

    def status(self, mission_id: str) -> ContractStatus:
        mission = self.get(mission_id)
        return ContractStatus(
            mission_id,
            CONTRACT_STATE[mission["status"]],  # type: ignore[arg-type]
            f"{mission['status']} · {mission['progress']['done']}/"
            f"{mission['progress']['total']} tareas",
        )

    def cancel(self, mission_id: str) -> bool:
        try:
            self.cancel_mission(mission_id, actor="core")
        except (MissionError, MissionNotFound):
            return False
        return True
