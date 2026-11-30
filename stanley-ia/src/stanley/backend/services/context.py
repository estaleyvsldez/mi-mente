"""Contexto de una operación y utilidades comunes de los servicios."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from stanley.backend.db.models import ActivityLog


@dataclass(frozen=True)
class RequestContext:
    actor: str = "api"
    request_id: str | None = None


def record_activity(
    session: Session,
    ctx: RequestContext,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Añade una entrada al registro de actividad dentro de la MISMA transacción."""
    session.add(
        ActivityLog(
            actor=ctx.actor,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            request_id=ctx.request_id,
            details=details or {},
        )
    )


def apply_changes(entity: object, changes: BaseModel) -> list[str]:
    """Aplica solo los campos enviados. Devuelve sus NOMBRES (nunca valores) para la actividad."""
    data = changes.model_dump(exclude_unset=True)
    changed = []
    for field_name, value in data.items():
        if getattr(entity, field_name) != value:
            setattr(entity, field_name, value)
            changed.append(field_name)
    return sorted(changed)
