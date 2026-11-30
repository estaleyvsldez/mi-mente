"""Esquemas comunes: sobre de respuesta, errores, paginación y validadores compartidos."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

MAX_JSON_BYTES = 64 * 1024
_SECRET_KEY = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|authorization|private[_-]?key|credential)",
    re.IGNORECASE,
)


class InputModel(BaseModel):
    """Base de las entradas: rechaza campos desconocidos y recorta espacios."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OutputModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Meta(BaseModel):
    request_id: str | None = None
    api_version: str = "v1"
    total: int | None = None
    limit: int | None = None
    offset: int | None = None


class ApiResponse[T](BaseModel):
    data: T
    meta: Meta = Field(default_factory=Meta)


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorBody
    meta: Meta = Field(default_factory=Meta)


def check_json_size(value: Any, field_name: str) -> Any:
    size = len(json.dumps(value, ensure_ascii=False, default=str).encode("utf-8"))
    if size > MAX_JSON_BYTES:
        raise ValueError(f"{field_name} supera {MAX_JSON_BYTES} bytes")
    return value


def reject_secret_keys(value: Any, path: str = "") -> Any:
    """Impide guardar credenciales en la base de datos (van en .env / almacén de secretos)."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if _SECRET_KEY.search(str(key)):
                raise ValueError(
                    f"No se permiten secretos en la base de datos (clave '{path}{key}'). "
                    "Usa variables de entorno (.env)."
                )
            reject_secret_keys(inner, f"{path}{key}.")
    elif isinstance(value, list):
        for item in value:
            reject_secret_keys(item, path)
    return value
