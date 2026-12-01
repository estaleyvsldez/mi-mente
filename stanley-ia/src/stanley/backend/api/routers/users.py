"""Usuarios y perfiles."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from stanley.backend.api.deps import Page, UoW
from stanley.backend.api.responses import ok, page
from stanley.backend.errors import ConflictError
from stanley.backend.schemas.common import ApiResponse
from stanley.backend.schemas.users import (
    ProfileRead,
    ProfileWrite,
    UserCreate,
    UserRead,
    UserUpdate,
)
from stanley.backend.services.users import UserService

router = APIRouter(prefix="/users", tags=["usuarios"])


def _is_self(request: Request, user_id: str) -> bool:
    identity = getattr(request.state, "identity", None)
    return identity is not None and identity.user_id == user_id


@router.post("", status_code=201, response_model=ApiResponse[UserRead])
def create_user(request: Request, uow: UoW, payload: UserCreate) -> ApiResponse[UserRead]:
    with uow.transaction() as session:
        data = UserRead.model_validate(UserService(session, uow.ctx).create(payload))
    return ok(request, data)


@router.get("", response_model=ApiResponse[list[UserRead]])
def list_users(request: Request, uow: UoW, pagination: Page) -> ApiResponse[list[UserRead]]:
    with uow.transaction() as session:
        items, total = UserService(session, uow.ctx).list_page(
            limit=pagination.limit, offset=pagination.offset
        )
        data = [UserRead.model_validate(u) for u in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)


@router.get("/{user_id}", response_model=ApiResponse[UserRead])
def get_user(request: Request, uow: UoW, user_id: str) -> ApiResponse[UserRead]:
    with uow.transaction() as session:
        data = UserRead.model_validate(UserService(session, uow.ctx).get(user_id))
    return ok(request, data)


@router.patch("/{user_id}", response_model=ApiResponse[UserRead])
def update_user(
    request: Request, uow: UoW, user_id: str, payload: UserUpdate
) -> ApiResponse[UserRead]:
    if _is_self(request, user_id) and (payload.role is not None or payload.is_active is False):
        raise ConflictError(
            "No puedes cambiar tu propio rol ni desactivarte (evita perder el acceso)"
        )
    with uow.transaction() as session:
        data = UserRead.model_validate(UserService(session, uow.ctx).update(user_id, payload))
    return ok(request, data)


@router.delete("/{user_id}", response_model=ApiResponse[dict[str, Any]])
def delete_user(request: Request, uow: UoW, user_id: str) -> ApiResponse[dict[str, Any]]:
    if _is_self(request, user_id):
        raise ConflictError("No puedes eliminar tu propia cuenta")
    with uow.transaction() as session:
        UserService(session, uow.ctx).delete(user_id)
    return ok(request, {"id": user_id, "deleted": True, "mode": "soft"})


@router.get("/{user_id}/profile", response_model=ApiResponse[ProfileRead])
def get_profile(request: Request, uow: UoW, user_id: str) -> ApiResponse[ProfileRead]:
    with uow.transaction() as session:
        data = ProfileRead.model_validate(UserService(session, uow.ctx).get_profile(user_id))
    return ok(request, data)


@router.put("/{user_id}/profile", response_model=ApiResponse[ProfileRead])
def put_profile(
    request: Request, uow: UoW, user_id: str, payload: ProfileWrite
) -> ApiResponse[ProfileRead]:
    with uow.transaction() as session:
        profile = UserService(session, uow.ctx).put_profile(user_id, payload)
        data = ProfileRead.model_validate(profile)
    return ok(request, data)
