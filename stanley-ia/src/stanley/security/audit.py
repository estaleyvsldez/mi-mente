"""Audit Logger de seguridad: quién, qué operación, con qué permiso, qué herramienta, resultado y
amenaza detectada.

Doble registro:

* tabla ``security_events`` de la base de datos (consultable desde la API y la interfaz);
* auditoría encadenada del núcleo (``AuditLog``, verificable con su cadena de *hashes*).

Antes de guardar, **todo** pasa por el Secrets Manager: ni contraseñas, ni tokens, ni claves
llegan nunca al registro. Un fallo al escribir en la base de datos no oculta el evento: queda en la
auditoría del núcleo y en el registro de errores.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import func, select

from stanley.backend.db import Database
from stanley.backend.db.models import SecurityEvent
from stanley.kernel import AuditLog
from stanley.security.secrets import SecretsManager

logger = logging.getLogger("stanley.security")
SEVERITIES = ("info", "low", "medium", "high", "critical")


class SecurityAudit:
    def __init__(self, db: Database, audit: AuditLog, secrets: SecretsManager) -> None:
        self.db = db
        self.audit = audit
        self.secrets = secrets

    def record(
        self,
        event: str,
        actor: str,
        *,
        result: str,
        module: str = "",
        operation: str = "",
        permission: str = "",
        tool: str = "",
        severity: str = "info",
        threats: list[dict[str, Any]] | None = None,
        details: dict[str, Any] | None = None,
        client: str = "",
        request_id: str = "",
    ) -> None:
        clean = self.secrets.redact_value(
            {
                "actor": actor[:100],
                "module": module[:40],
                "operation": operation[:200],
                "permission": permission[:10],
                "tool": tool[:60],
                "result": result[:20],
                "severity": severity if severity in SEVERITIES else "info",
                "threats": threats or [],
                "details": details or {},
                "client": client[:100],
            }
        )
        try:
            with self.db.transaction() as session:
                session.add(SecurityEvent(event=event[:40], request_id=request_id[:64], **clean))
        except Exception:
            logger.exception("No se pudo guardar el evento de seguridad %s", event)
        try:
            self.audit.append(f"security.{event}", clean["actor"], clean)
        except Exception:
            logger.exception("No se pudo escribir en la auditoría del núcleo (%s)", event)
        if clean["severity"] in {"high", "critical"}:
            logger.warning("Seguridad: %s (%s) por %s", event, clean["result"], clean["actor"])

    def events(
        self,
        *,
        event: str | None = None,
        actor: str | None = None,
        severity: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        query = select(SecurityEvent).order_by(SecurityEvent.id.desc())
        if event:
            query = query.where(SecurityEvent.event == event)
        if actor:
            query = query.where(SecurityEvent.actor == actor)
        if severity:
            query = query.where(SecurityEvent.severity == severity)
        with self.db.transaction() as session:
            rows = session.scalars(query.limit(limit).offset(offset)).all()
            return [_event(r) for r in rows]

    def counts(self, since: Any) -> dict[str, int]:
        with self.db.transaction() as session:
            rows = session.execute(
                select(SecurityEvent.event, func.count())
                .where(SecurityEvent.ts >= since)
                .group_by(SecurityEvent.event)
            ).all()
            return {name: int(n) for name, n in rows}


def _event(row: SecurityEvent) -> dict[str, Any]:
    return {
        "id": row.id,
        "ts": row.ts.isoformat(),
        "actor": row.actor,
        "event": row.event,
        "module": row.module,
        "operation": row.operation,
        "permission": row.permission,
        "tool": row.tool,
        "result": row.result,
        "severity": row.severity,
        "threats": row.threats,
        "details": row.details,
        "client": row.client,
        "request_id": row.request_id,
    }
