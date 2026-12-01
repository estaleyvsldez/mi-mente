"""SECURITY ENGINE: une los componentes de seguridad y los ofrece al resto de STANLEY.

=====================  ===================================================================
Componente             Implementación
=====================  ===================================================================
Authentication         :class:`~stanley.security.auth.AuthManager`
Authorization          :meth:`SecurityEngine.permission_check` + middleware de la API
Permission System      :mod:`stanley.security.permissions` (READ/WRITE/EXECUTE/ADMIN)
Secrets Manager        :class:`~stanley.security.secrets.SecretsManager`
Input Validator        :class:`~stanley.security.validation.InputValidator`
Output Validator       :class:`~stanley.security.validation.OutputValidator`
Threat Detector        :class:`~stanley.security.threats.ThreatDetector`
Audit Logger           :class:`~stanley.security.audit.SecurityAudit`
Sandbox Manager        :class:`~stanley.security.sandbox.SandboxManager`
Security Monitor       :meth:`SecurityEngine.status`
Protección herramien.  :class:`~stanley.security.guard.ToolGuard`
=====================  ===================================================================
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select

from stanley.backend.db import Database
from stanley.backend.db.base import utcnow
from stanley.backend.db.models import User, UserPermission
from stanley.kernel import AuditLog
from stanley.security.audit import SecurityAudit
from stanley.security.auth import AuthManager, AuthPolicy
from stanley.security.guard import ToolGuard
from stanley.security.permissions import Level, effective_levels
from stanley.security.sandbox import SandboxManager
from stanley.security.secrets import SecretsManager, install_logging_redaction
from stanley.security.threats import ThreatDetector
from stanley.security.validation import InputValidator, OutputValidator


class SecurityEngine:
    def __init__(
        self,
        db: Database,
        audit: AuditLog,
        *,
        sandbox_dir: Path,
        secrets: SecretsManager | None = None,
        policy: AuthPolicy | None = None,
    ) -> None:
        self.db = db
        self.secrets = secrets or SecretsManager()
        install_logging_redaction(self.secrets)
        self.detector = ThreatDetector()
        self.inputs = InputValidator(self.detector)
        self.outputs = OutputValidator(self.secrets, self.detector)
        self.audit = SecurityAudit(db, audit, self.secrets)
        self.auth = AuthManager(db, policy)
        self.sandbox = SandboxManager(sandbox_dir, redact=self.secrets.redact)
        self.guard = ToolGuard(self.audit, self.permission_check)

    def permission_check(self, actor: str, module: str, level: Level) -> bool:
        """¿Puede ``actor`` (una persona registrada) usar ``module`` con ``level``?

        Antes de configurar el primer propietario (sin cuentas con contraseña) no hay identidades
        que comprobar: es el modo local del Bloque 5, solo accesible desde este equipo porque la
        API exige sesión en cuanto existe un propietario (y siempre fuera de 127.0.0.1).
        """
        with self.db.transaction() as session:
            user = session.scalar(
                select(User).where(User.username == actor, User.deleted_at.is_(None))
            )
            if user is None:
                return self.auth.needs_bootstrap()
            if not user.is_active:
                return False
            overrides = {
                r.module: r.level
                for r in session.scalars(
                    select(UserPermission).where(UserPermission.user_id == user.id)
                )
            }
            role = "service" if user.is_service else user.role.value
            return effective_levels(role, overrides).get(module, Level.NONE) >= level

    def status(self) -> dict[str, Any]:
        """Security Monitor: estado actual y actividad de las últimas 24 horas."""
        since = utcnow() - timedelta(hours=24)
        counts = self.audit.counts(since)
        threats = [
            e for e in self.audit.events(limit=200) if e["threats"] and e["ts"] >= since.isoformat()
        ]
        by_category: dict[str, int] = {}
        for event in threats:
            for threat in event["threats"]:
                category = threat.get("category", "?")
                by_category[category] = by_category.get(category, 0) + 1
        return {
            "auth": {
                "configured": not self.auth.needs_bootstrap(),
                "active_sessions": len(self.auth.active_sessions()),
                "locked_accounts": self.auth.locked_accounts(),
                "policy": {
                    "session_hours": self.auth.policy.session_hours,
                    "idle_minutes": self.auth.policy.idle_minutes,
                    "max_failed": self.auth.policy.max_failed,
                    "lockout_minutes": self.auth.policy.lockout_minutes,
                    "password_hash": "scrypt",  # pragma: allowlist secret - nombre del algoritmo
                },
            },
            "last_24h": {
                "events": counts,
                "login_failed": counts.get("login_failed", 0),
                "access_denied": counts.get("access_denied", 0),
                "tool_denied": counts.get("tool_denied", 0),
                "threats_detected": len(threats),
                "threats_by_category": by_category,
            },
            "sandbox": self.sandbox.describe(),
            "secrets": self.secrets.inventory(),
            "recent": self.audit.events(limit=15),
        }
