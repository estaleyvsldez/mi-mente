"""Identificadores y marcas de tiempo."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

_PREFIX = re.compile(r"^[a-z][a-z0-9]{0,15}$")


def new_id(prefix: str) -> str:
    """Devuelve un identificador único con prefijo legible, p. ej. ``apr_3f2a…``."""
    if not _PREFIX.fullmatch(prefix):
        raise ValueError(f"Prefijo de identificador inválido: {prefix!r}")
    return f"{prefix}_{uuid.uuid4().hex}"


def utc_now() -> datetime:
    """Hora actual en UTC con zona horaria explícita."""
    return datetime.now(UTC)
