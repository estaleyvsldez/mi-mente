"""Servicio de usuarios y perfiles."""

from __future__ import annotations

from sqlalchemy.orm import Session

from stanley.backend.db.base import utcnow
from stanley.backend.db.models import User, UserProfile
from stanley.backend.errors import ConflictError, NotFoundError
from stanley.backend.repositories import Repository
from stanley.backend.schemas.users import ProfileWrite, UserCreate, UserUpdate
from stanley.backend.services.context import RequestContext, apply_changes, record_activity


class UserService:
    def __init__(self, session: Session, ctx: RequestContext) -> None:
        self.session = session
        self.ctx = ctx
        self.repo = Repository(session, User)

    def create(self, data: UserCreate) -> User:
        if self.repo.find_one(User.username == data.username) is not None:
            raise ConflictError(
                "Ya existe un usuario con ese nombre", details={"field": "username"}
            )
        user = self.repo.add(User(**data.model_dump()))
        record_activity(self.session, self.ctx, "create", "user", user.id)
        return user

    def get(self, user_id: str) -> User:
        user = self.repo.get(user_id)
        if user is None:
            raise NotFoundError("Usuario no encontrado", details={"id": user_id})
        return user

    def list_page(self, *, limit: int, offset: int) -> tuple[list[User], int]:
        return self.repo.page(order_by=[User.created_at, User.username], limit=limit, offset=offset)

    def update(self, user_id: str, data: UserUpdate) -> User:
        user = self.get(user_id)
        changed = apply_changes(user, data)
        self.repo.flush()
        if changed:
            record_activity(self.session, self.ctx, "update", "user", user.id, {"fields": changed})
        return user

    def delete(self, user_id: str) -> None:
        """Borrado controlado: desactiva y marca como borrado; conserva el historial."""
        user = self.get(user_id)
        user.is_active = False
        user.deleted_at = utcnow()
        self.repo.flush()
        record_activity(self.session, self.ctx, "delete", "user", user.id, {"mode": "soft"})

    def get_profile(self, user_id: str) -> UserProfile:
        user = self.get(user_id)
        if user.profile is None:
            raise NotFoundError("El usuario no tiene perfil", details={"id": user_id})
        return user.profile

    def put_profile(self, user_id: str, data: ProfileWrite) -> UserProfile:
        user = self.get(user_id)
        if user.profile is None:
            user.profile = UserProfile(user_id=user.id, **data.model_dump())
        else:
            for key, value in data.model_dump().items():
                setattr(user.profile, key, value)
        self.repo.flush()
        record_activity(self.session, self.ctx, "upsert", "user_profile", user.id)
        return user.profile
