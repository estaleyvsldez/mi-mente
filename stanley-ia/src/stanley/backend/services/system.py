"""Servicios de configuración, modelos de IA (solo configuración), actividad y eventos."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from stanley.backend.db.models import (
    ActivityLog,
    ExecutionRun,
    ModelConfig,
    Project,
    SystemEvent,
    SystemSetting,
    Task,
    User,
)
from stanley.backend.errors import ConflictError, NotFoundError
from stanley.backend.repositories import Repository
from stanley.backend.schemas.system import ModelConfigCreate, ModelConfigUpdate, SettingWrite
from stanley.backend.services.context import RequestContext, apply_changes, record_activity


class SettingService:
    def __init__(self, session: Session, ctx: RequestContext) -> None:
        self.session = session
        self.ctx = ctx
        self.repo = Repository(session, SystemSetting)

    def list_page(self, *, limit: int, offset: int) -> tuple[list[SystemSetting], int]:
        return self.repo.page(order_by=[SystemSetting.key], limit=limit, offset=offset)

    def get(self, key: str) -> SystemSetting:
        setting = self.repo.get(key)
        if setting is None:
            raise NotFoundError("Configuración no encontrada", details={"key": key})
        return setting

    def put(self, key: str, data: SettingWrite) -> tuple[SystemSetting, bool]:
        setting = self.repo.get(key)
        created = setting is None
        if setting is None:
            setting = self.repo.add(SystemSetting(key=key, **data.model_dump()))
        else:
            setting.value = data.value
            setting.description = data.description
            self.repo.flush()
        action = "create" if created else "update"
        record_activity(self.session, self.ctx, action, "setting", key)
        return setting, created

    def delete(self, key: str) -> None:
        self.repo.delete_hard(self.get(key))
        record_activity(self.session, self.ctx, "delete", "setting", key)


class ModelConfigService:
    """Guarda CONFIGURACIÓN de modelos. No conecta ni ejecuta ningún modelo (bloque posterior)."""

    def __init__(self, session: Session, ctx: RequestContext) -> None:
        self.session = session
        self.ctx = ctx
        self.repo = Repository(session, ModelConfig)

    def create(self, data: ModelConfigCreate) -> ModelConfig:
        if self.repo.find_one(ModelConfig.name == data.name) is not None:
            raise ConflictError("Ya existe una configuración con ese nombre")
        config = self.repo.add(ModelConfig(**data.model_dump()))
        record_activity(self.session, self.ctx, "create", "model_config", config.id)
        return config

    def get(self, config_id: str) -> ModelConfig:
        config = self.repo.get(config_id)
        if config is None:
            raise NotFoundError("Configuración de modelo no encontrada", details={"id": config_id})
        return config

    def list_page(self, *, limit: int, offset: int) -> tuple[list[ModelConfig], int]:
        return self.repo.page(order_by=[ModelConfig.name], limit=limit, offset=offset)

    def update(self, config_id: str, data: ModelConfigUpdate) -> ModelConfig:
        config = self.get(config_id)
        changed = apply_changes(config, data)
        self.repo.flush()
        if changed:
            details = {"fields": changed}
            record_activity(self.session, self.ctx, "update", "model_config", config.id, details)
        return config

    def delete(self, config_id: str) -> None:
        config = self.get(config_id)
        self.repo.delete_hard(config)
        record_activity(self.session, self.ctx, "delete", "model_config", config_id)


class ActivityService:
    def __init__(self, session: Session) -> None:
        self.repo = Repository(session, ActivityLog)

    def list_page(
        self, *, entity_type: str | None, entity_id: str | None, limit: int, offset: int
    ) -> tuple[list[ActivityLog], int]:
        conditions = []
        if entity_type:
            conditions.append(ActivityLog.entity_type == entity_type)
        if entity_id:
            conditions.append(ActivityLog.entity_id == entity_id)
        order = [ActivityLog.id.desc()]
        return self.repo.page(*conditions, order_by=order, limit=limit, offset=offset)


class SystemEventService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = Repository(session, SystemEvent)

    def record(self, kind: str, message: str, details: dict[str, Any] | None = None) -> None:
        self.session.add(SystemEvent(kind=kind, message=message, details=details or {}))

    def list_page(
        self, *, kind: str | None, limit: int, offset: int
    ) -> tuple[list[SystemEvent], int]:
        conditions = [SystemEvent.kind == kind] if kind else []
        order = [SystemEvent.id.desc()]
        return self.repo.page(*conditions, order_by=order, limit=limit, offset=offset)

    def count(self, kind: str) -> int:
        query = select(func.count()).select_from(SystemEvent).where(SystemEvent.kind == kind)
        return int(self.session.scalar(query) or 0)


def table_counts(session: Session) -> dict[str, int]:
    """Número de filas vivas por entidad (para el endpoint de estado)."""
    counted: dict[str, Any] = {
        "users": User,
        "projects": Project,
        "tasks": Task,
        "execution_runs": ExecutionRun,
        "model_configs": ModelConfig,
        "activity_log": ActivityLog,
        "system_events": SystemEvent,
    }
    result: dict[str, int] = {}
    for name, model in counted.items():
        query = select(func.count()).select_from(model)
        if hasattr(model, "deleted_at"):
            query = query.where(model.deleted_at.is_(None))
        result[name] = int(session.scalar(query) or 0)
    return result
