"""Construcción de respuestas con el sobre estándar ``{"data": ..., "meta": {...}}``."""

from __future__ import annotations

from fastapi import Request

from stanley.backend.config import API_VERSION
from stanley.backend.schemas.common import ApiResponse, Meta


def meta(request: Request, **extra: int | None) -> Meta:
    return Meta(
        request_id=getattr(request.state, "request_id", None), api_version=API_VERSION, **extra
    )


def ok[T](request: Request, data: T) -> ApiResponse[T]:
    return ApiResponse[T](data=data, meta=meta(request))


def page[T](request: Request, data: T, *, total: int, limit: int, offset: int) -> ApiResponse[T]:
    return ApiResponse[T](data=data, meta=meta(request, total=total, limit=limit, offset=offset))
