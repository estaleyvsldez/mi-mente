"""Servicio del historial de ejecuciones y sus resultados.

Máquina de estados de una ejecución::

    queued ──► running ──► succeeded | failed | cancelled
       └──────────────────► cancelled

Los estados finales son inmutables y el historial no se borra.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from stanley.backend.db.base import utcnow
from stanley.backend.db.models import ExecutionRun, RunResult, RunStatus
from stanley.backend.errors import ConflictError, DomainValidationError, NotFoundError
from stanley.backend.repositories import Repository
from stanley.backend.schemas.runs import ResultCreate, RunCreate, RunUpdate
from stanley.backend.services.context import RequestContext, record_activity
from stanley.backend.services.projects import ProjectService, TaskService

TRANSITIONS: dict[RunStatus, frozenset[RunStatus]] = {
    RunStatus.QUEUED: frozenset({RunStatus.RUNNING, RunStatus.CANCELLED}),
    RunStatus.RUNNING: frozenset({RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELLED}),
    RunStatus.SUCCEEDED: frozenset(),
    RunStatus.FAILED: frozenset(),
    RunStatus.CANCELLED: frozenset(),
}
FINAL_STATES = frozenset(s for s, nxt in TRANSITIONS.items() if not nxt)


class RunService:
    def __init__(self, session: Session, ctx: RequestContext) -> None:
        self.session = session
        self.ctx = ctx
        self.repo = Repository(session, ExecutionRun)
        self.results = Repository(session, RunResult)

    def create(self, data: RunCreate) -> ExecutionRun:
        project_id = data.project_id
        if data.task_id is not None:
            task = TaskService(self.session, self.ctx).get(data.task_id)
            if project_id is not None and project_id != task.project_id:
                raise DomainValidationError("La tarea no pertenece al proyecto indicado")
            project_id = task.project_id
        if project_id is not None:
            ProjectService(self.session, self.ctx).get(project_id)
        now = utcnow()
        run = ExecutionRun(
            **data.model_dump(exclude={"project_id"}), project_id=project_id, created_at=now
        )
        if run.status is RunStatus.RUNNING:
            run.started_at = now  # mismo instante: nunca "empieza" antes de crearse
        self.repo.add(run)
        record_activity(self.session, self.ctx, "create", "run", run.id, {"kind": run.kind})
        return run

    def get(self, run_id: str) -> ExecutionRun:
        run = self.repo.get(run_id)
        if run is None:
            raise NotFoundError("Ejecución no encontrada", details={"id": run_id})
        return run

    def list_page(
        self,
        *,
        project_id: str | None,
        task_id: str | None,
        status: RunStatus | None,
        limit: int,
        offset: int,
    ) -> tuple[list[ExecutionRun], int]:
        conditions = []
        if project_id:
            conditions.append(ExecutionRun.project_id == project_id)
        if task_id:
            conditions.append(ExecutionRun.task_id == task_id)
        if status:
            conditions.append(ExecutionRun.status == status)
        order = [ExecutionRun.created_at.desc(), ExecutionRun.id]
        return self.repo.page(*conditions, order_by=order, limit=limit, offset=offset)

    def update(self, run_id: str, data: RunUpdate) -> ExecutionRun:
        run = self.get(run_id)
        if data.status not in TRANSITIONS[run.status]:
            raise ConflictError(
                f"Transición no permitida: {run.status.value} → {data.status.value}",
                details={"from": run.status.value, "to": data.status.value},
            )
        now = utcnow()
        if data.status is RunStatus.RUNNING:
            run.started_at = now
        if data.status in FINAL_STATES:
            run.finished_at = now
        run.status = data.status
        if data.exit_code is not None:
            run.exit_code = data.exit_code
        if data.summary is not None:
            run.summary = data.summary
        self.repo.flush()
        details = {"status": run.status.value}
        record_activity(self.session, self.ctx, "update", "run", run.id, details)
        return run

    def add_result(self, run_id: str, data: ResultCreate) -> RunResult:
        run = self.get(run_id)
        result = self.results.add(RunResult(run_id=run.id, **data.model_dump()))
        details = {"outcome": result.outcome.value}
        record_activity(self.session, self.ctx, "create", "run_result", result.id, details)
        return result

    def list_results(self, run_id: str, *, limit: int, offset: int) -> tuple[list[RunResult], int]:
        run = self.get(run_id)
        return self.results.page(
            RunResult.run_id == run.id,
            order_by=[RunResult.created_at, RunResult.name],
            limit=limit,
            offset=offset,
        )
