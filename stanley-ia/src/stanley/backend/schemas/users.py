"""Esquemas de usuarios y perfiles."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator

from stanley.backend.db.models import UserRole
from stanley.backend.schemas.common import (
    InputModel,
    OutputModel,
    check_json_size,
    reject_secret_keys,
)

Username = Annotated[str, Field(pattern=r"^[a-z0-9_.-]{3,50}$")]
DisplayName = Annotated[str, Field(min_length=1, max_length=100)]
Email = Annotated[str, Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class UserCreate(InputModel):
    username: Username
    display_name: DisplayName
    email: Email | None = None
    role: UserRole = UserRole.MEMBER


class UserUpdate(InputModel):
    display_name: DisplayName | None = None
    email: Email | None = None
    role: UserRole | None = None
    is_active: bool | None = None


class UserRead(OutputModel):
    id: str
    username: str
    display_name: str
    email: str | None
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProfileWrite(InputModel):
    language: Annotated[str, Field(pattern=r"^[a-z]{2}(-[A-Z]{2})?$")] = "es"
    timezone: Annotated[str, Field(max_length=64)] = "UTC"
    preferences: dict[str, Any] = Field(default_factory=dict)

    @field_validator("timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"Zona horaria desconocida: {value!r}") from None
        return value

    @field_validator("preferences")
    @classmethod
    def _safe_preferences(cls, value: dict[str, Any]) -> dict[str, Any]:
        return dict(check_json_size(reject_secret_keys(value), "preferences"))


class ProfileRead(OutputModel):
    user_id: str
    language: str
    timezone: str
    preferences: dict[str, Any]
    updated_at: datetime
