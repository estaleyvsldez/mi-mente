"""Manejo centralizado de errores: siempre ``{"error": {...}, "meta": {...}}``.

Nunca se devuelven trazas, rutas internas ni los valores enviados por el cliente (podrían contener
datos sensibles). Los errores 500 se registran en el servidor con su ``request_id``.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from stanley.backend.config import API_VERSION
from stanley.backend.errors import BackendError

logger = logging.getLogger("stanley.backend")


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = {
        "error": {"code": code, "message": message, "details": details or {}},
        "meta": {
            "request_id": getattr(request.state, "request_id", None),
            "api_version": API_VERSION,
        },
    }
    return JSONResponse(body, status_code=status_code, headers=headers)


def _validation_details(exc: RequestValidationError) -> dict[str, Any]:
    errors = [
        {
            "loc": [str(part) for part in err.get("loc", ())],
            "msg": err.get("msg", ""),
            "type": err.get("type", ""),
        }
        for err in exc.errors()
    ]
    return {"errors": errors}


async def _backend_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, BackendError)  # noqa: S101
    if exc.http_status >= 500:
        logger.error("Error del backend [%s]: %s", exc.code, exc.message)
    return error_response(request, exc.http_status, exc.code, exc.message, exc.details)


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    details = _validation_details(exc)
    return error_response(request, 422, "validation_error", "Datos de entrada inválidos", details)


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else "Error HTTP"
    return error_response(request, exc.status_code, code, message, headers=exc.headers)


async def _integrity_error(request: Request, exc: Exception) -> JSONResponse:
    return error_response(request, 409, "conflict", "Conflicto con los datos existentes")


async def _operational_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Base de datos no disponible: %s", type(exc).__name__)
    return error_response(
        request, 503, "database_unavailable", "La base de datos no está disponible"
    )


async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    logger.exception("Error no controlado (request_id=%s)", request_id, exc_info=exc)
    return error_response(request, 500, "internal_error", "Error interno del servidor")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(BackendError, _backend_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(IntegrityError, _integrity_error)
    app.add_exception_handler(OperationalError, _operational_error)
    app.add_exception_handler(Exception, _unhandled)
