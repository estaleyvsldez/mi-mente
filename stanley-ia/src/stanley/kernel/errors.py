"""Jerarquía de errores del núcleo de STANLEY."""

from __future__ import annotations


class StanleyError(Exception):
    """Error base de STANLEY."""


class ConfigError(StanleyError):
    """Configuración inválida o ilegible."""


class PermissionDenied(StanleyError):
    """La política de permisos deniega la acción."""


class ApprovalRequired(StanleyError):
    """La acción solo puede ejecutarse con una aprobación humana válida."""


class AuditIntegrityError(StanleyError):
    """El registro de auditoría ha sido alterado o está corrupto."""


class StorageError(StanleyError):
    """Fallo del almacenamiento persistente."""
