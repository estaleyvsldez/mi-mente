"""Errores de dominio del backend. La capa API los traduce a respuestas HTTP estructuradas."""

from __future__ import annotations

from typing import Any


class BackendError(Exception):
    code = "backend_error"
    http_status = 500

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(BackendError):
    code = "not_found"
    http_status = 404


class ConflictError(BackendError):
    code = "conflict"
    http_status = 409


class DomainValidationError(BackendError):
    code = "validation_error"
    http_status = 422


class DatabaseUnavailableError(BackendError):
    code = "database_unavailable"
    http_status = 503
