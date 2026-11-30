"""Núcleo mínimo de STANLEY: configuración, permisos, auditoría y almacenamiento.

Diseñado según la arquitectura del Bloque 1 para que STANLEY CORE lo reutilice sin duplicarlo.
"""

from stanley.kernel.audit import AuditLog, AuditRecord, VerificationResult
from stanley.kernel.config import Settings
from stanley.kernel.errors import (
    ApprovalRequired,
    AuditIntegrityError,
    ConfigError,
    PermissionDenied,
    StanleyError,
    StorageError,
)
from stanley.kernel.permissions import (
    Action,
    ActionRequest,
    Approval,
    Decision,
    Level,
    Outcome,
    PermissionGuard,
    PermissionPolicy,
)
from stanley.kernel.runtime import Kernel
from stanley.kernel.storage import Document, DocumentStore, SQLiteStore

__all__ = [
    "Action",
    "ActionRequest",
    "Approval",
    "ApprovalRequired",
    "AuditIntegrityError",
    "AuditLog",
    "AuditRecord",
    "ConfigError",
    "Decision",
    "Document",
    "DocumentStore",
    "Kernel",
    "Level",
    "Outcome",
    "PermissionDenied",
    "PermissionGuard",
    "PermissionPolicy",
    "SQLiteStore",
    "Settings",
    "StanleyError",
    "StorageError",
    "VerificationResult",
]
