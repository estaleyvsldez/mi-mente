"""Lectura y escritura de misiones en la base de datos del backend (serialización y eventos)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from stanley.backend.db.models import (
    Mission,
    MissionApproval,
    MissionEvent,
    MissionTask,
    MissionTaskDependency,
)


def now() -> datetime:
    return datetime.now(UTC)


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def event(
    session: Session,
    mission_id: str,
    kind: str,
    message: str,
    *,
    task: str = "",
    data: dict[str, Any] | None = None,
) -> None:
    session.add(
        MissionEvent(
            mission_id=mission_id, task_key=task, kind=kind, message=message[:2000], data=data or {}
        )
    )


def deps_by_task(session: Session, mission_id: str) -> dict[str, list[str]]:
    rows = session.execute(
        select(MissionTaskDependency.task_id, MissionTask.key)
        .join(MissionTask, MissionTask.id == MissionTaskDependency.depends_on_id)
        .where(MissionTask.mission_id == mission_id)
    ).all()
    out: dict[str, list[str]] = {}
    for task_id, key in rows:
        out.setdefault(task_id, []).append(key)
    return out


def task_dict(t: MissionTask, deps: list[str]) -> dict[str, Any]:
    return {
        "id": t.id,
        "key": t.key,
        "position": t.position,
        "title": t.title,
        "objective": t.objective,
        "expected_result": t.expected_result,
        "agent_id": t.agent_id,
        "action": t.action,
        "params": t.params,
        "acceptance": t.acceptance,
        "status": t.status,
        "priority": t.priority,
        "required": t.required,
        "level": t.level,
        "attempts": t.attempts,
        "max_attempts": t.max_attempts,
        "output": t.output,
        "result": t.result,
        "review": t.review,
        "error": t.error,
        "blocked_reason": t.blocked_reason,
        "tokens": t.tokens,
        "model_used": t.model_used,
        "started_at": iso(t.started_at),
        "finished_at": iso(t.finished_at),
        "duration_ms": t.duration_ms,
        "depends_on": sorted(deps, key=lambda k: int(k[1:])),
    }


def load_tasks(session: Session, mission_id: str) -> dict[str, dict[str, Any]]:
    deps = deps_by_task(session, mission_id)
    rows = session.scalars(
        select(MissionTask)
        .where(MissionTask.mission_id == mission_id)
        .order_by(MissionTask.position)
    ).all()
    return {t.key: task_dict(t, deps.get(t.id, [])) for t in rows}


def mission_dict(m: Mission) -> dict[str, Any]:
    return {
        "id": m.id,
        "name": m.name,
        "description": m.description,
        "objective": m.objective,
        "expected_result": m.expected_result,
        "status": m.status,
        "priority": m.priority,
        "complexity": m.complexity,
        "template": m.template,
        "risks": m.risks,
        "resources": m.resources,
        "limits": m.limits,
        "inputs": m.inputs,
        "workspace": m.workspace,
        "result": m.result,
        "result_data": m.result_data,
        "error": m.error,
        "tokens_used": m.tokens_used,
        "cost_usd": m.cost_usd,
        "models_used": m.models_used,
        "project_id": m.project_id,
        "created_by": m.created_by,
        "source": m.source,
        "created_at": iso(m.created_at),
        "updated_at": iso(m.updated_at),
        "started_at": iso(m.started_at),
        "finished_at": iso(m.finished_at),
        "run_seconds": round(m.run_seconds, 2),
    }


def approval_dict(a: MissionApproval) -> dict[str, Any]:
    return {
        "id": a.id,
        "mission_id": a.mission_id,
        "task_id": a.task_id,
        "level": a.level,
        "action": a.action,
        "explanation": a.explanation,
        "params": a.params,
        "status": a.status,
        "requested_at": iso(a.requested_at),
        "expires_at": iso(a.expires_at),
        "decided_at": iso(a.decided_at),
        "decided_by": a.decided_by,
        "reason": a.reason,
        "used": a.used,
        "confirmation_required": f"CONFIRMO {a.action}" if a.level >= 3 else None,
    }
