"""Configuración del sistema y configuración de modelos de IA (sin conectar ningún modelo)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Request, Response

from stanley.backend.api.deps import Page, UoW
from stanley.backend.api.responses import ok, page
from stanley.backend.schemas.common import ApiResponse
from stanley.backend.schemas.system import (
    ModelConfigCreate,
    ModelConfigRead,
    ModelConfigUpdate,
    SettingRead,
    SettingWrite,
)
from stanley.backend.services.system import ModelConfigService, SettingService

router = APIRouter(tags=["configuración"])
SettingKeyPath = Annotated[str, Path(pattern=r"^[a-z][a-z0-9_.]{1,99}$")]


@router.get("/settings", response_model=ApiResponse[list[SettingRead]])
def list_settings(request: Request, uow: UoW, pagination: Page) -> ApiResponse[list[SettingRead]]:
    with uow.transaction() as session:
        items, total = SettingService(session, uow.ctx).list_page(
            limit=pagination.limit, offset=pagination.offset
        )
        data = [SettingRead.model_validate(s) for s in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)


@router.get("/settings/{key}", response_model=ApiResponse[SettingRead])
def get_setting(request: Request, uow: UoW, key: SettingKeyPath) -> ApiResponse[SettingRead]:
    with uow.transaction() as session:
        data = SettingRead.model_validate(SettingService(session, uow.ctx).get(key))
    return ok(request, data)


@router.put("/settings/{key}", response_model=ApiResponse[SettingRead])
def put_setting(
    request: Request, response: Response, uow: UoW, key: SettingKeyPath, payload: SettingWrite
) -> ApiResponse[SettingRead]:
    with uow.transaction() as session:
        setting, created = SettingService(session, uow.ctx).put(key, payload)
        data = SettingRead.model_validate(setting)
    response.status_code = 201 if created else 200
    return ok(request, data)


@router.delete("/settings/{key}", response_model=ApiResponse[dict[str, Any]])
def delete_setting(request: Request, uow: UoW, key: SettingKeyPath) -> ApiResponse[dict[str, Any]]:
    with uow.transaction() as session:
        SettingService(session, uow.ctx).delete(key)
    return ok(request, {"key": key, "deleted": True})


@router.post("/model-configs", status_code=201, response_model=ApiResponse[ModelConfigRead])
def create_model_config(
    request: Request, uow: UoW, payload: ModelConfigCreate
) -> ApiResponse[ModelConfigRead]:
    with uow.transaction() as session:
        config = ModelConfigService(session, uow.ctx).create(payload)
        data = ModelConfigRead.model_validate(config)
    return ok(request, data)


@router.get("/model-configs", response_model=ApiResponse[list[ModelConfigRead]])
def list_model_configs(
    request: Request, uow: UoW, pagination: Page
) -> ApiResponse[list[ModelConfigRead]]:
    with uow.transaction() as session:
        items, total = ModelConfigService(session, uow.ctx).list_page(
            limit=pagination.limit, offset=pagination.offset
        )
        data = [ModelConfigRead.model_validate(c) for c in items]
    return page(request, data, total=total, limit=pagination.limit, offset=pagination.offset)


@router.get("/model-configs/{config_id}", response_model=ApiResponse[ModelConfigRead])
def get_model_config(request: Request, uow: UoW, config_id: str) -> ApiResponse[ModelConfigRead]:
    with uow.transaction() as session:
        data = ModelConfigRead.model_validate(ModelConfigService(session, uow.ctx).get(config_id))
    return ok(request, data)


@router.patch("/model-configs/{config_id}", response_model=ApiResponse[ModelConfigRead])
def update_model_config(
    request: Request, uow: UoW, config_id: str, payload: ModelConfigUpdate
) -> ApiResponse[ModelConfigRead]:
    with uow.transaction() as session:
        config = ModelConfigService(session, uow.ctx).update(config_id, payload)
        data = ModelConfigRead.model_validate(config)
    return ok(request, data)


@router.delete("/model-configs/{config_id}", response_model=ApiResponse[dict[str, Any]])
def delete_model_config(request: Request, uow: UoW, config_id: str) -> ApiResponse[dict[str, Any]]:
    with uow.transaction() as session:
        ModelConfigService(session, uow.ctx).delete(config_id)
    return ok(request, {"id": config_id, "deleted": True})
