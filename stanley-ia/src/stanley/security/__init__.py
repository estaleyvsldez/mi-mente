"""STANLEY SECURITY ENGINE (Bloque 12): autenticación, permisos, secretos, validación, amenazas,
auditoría, sandbox y monitor de seguridad. Ver ``docs/security/``."""

from stanley.security.actors import AI_ACTORS, actor_kind, is_human, is_untrusted_origin
from stanley.security.auth import AuthError, AuthManager, AuthPolicy, Identity
from stanley.security.commands import CommandDecision, CommandPolicy
from stanley.security.engine import SecurityEngine
from stanley.security.guard import GuardDenied, GuardRequest, ToolGuard
from stanley.security.permissions import Level, route_permission
from stanley.security.sandbox import Limits, SandboxManager, SandboxResult
from stanley.security.secrets import SecretsManager
from stanley.security.threats import ThreatDetector, ThreatReport
from stanley.security.validation import InputRejected, InputValidator, OutputValidator

__all__ = [
    "AI_ACTORS",
    "AuthError",
    "AuthManager",
    "AuthPolicy",
    "CommandDecision",
    "CommandPolicy",
    "GuardDenied",
    "GuardRequest",
    "Identity",
    "InputRejected",
    "InputValidator",
    "Level",
    "Limits",
    "OutputValidator",
    "SandboxManager",
    "SandboxResult",
    "SecretsManager",
    "SecurityEngine",
    "ThreatDetector",
    "ThreatReport",
    "ToolGuard",
    "actor_kind",
    "is_human",
    "is_untrusted_origin",
    "route_permission",
]
