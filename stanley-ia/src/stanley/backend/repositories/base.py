"""Repositorio genérico sobre SQLAlchemy.

Todas las consultas se construyen con la API de expresiones de SQLAlchemy (parámetros enlazados):
no hay SQL concatenado, lo que evita la inyección SQL. Las violaciones de unicidad o integridad se
traducen a :class:`ConflictError`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from stanley.backend.db.base import Base
from stanley.backend.errors import ConflictError

MAX_LIMIT = 200


class Repository[M: Base]:
    model: type[M]

    def __init__(self, session: Session, model: type[M]) -> None:
        self.session = session
        self.model = model

    def _soft_deletable(self) -> bool:
        return hasattr(self.model, "deleted_at")

    def _base_query(self, include_deleted: bool) -> Select[M]:
        query = select(self.model)
        if self._soft_deletable() and not include_deleted:
            query = query.where(self.model.deleted_at.is_(None))  # type: ignore[attr-defined]
        return query

    def get(self, entity_id: Any, *, include_deleted: bool = False) -> M | None:
        entity = self.session.get(self.model, entity_id)
        if entity is None:
            return None
        if self._soft_deletable() and not include_deleted and entity.deleted_at is not None:  # type: ignore[attr-defined]
            return None
        return entity

    def find_one(self, *conditions: ColumnElement[bool]) -> M | None:
        return self.session.scalars(self._base_query(False).where(*conditions)).first()

    def page(
        self,
        *conditions: ColumnElement[bool],
        order_by: Sequence[Any] = (),
        limit: int = 50,
        offset: int = 0,
        include_deleted: bool = False,
    ) -> tuple[list[M], int]:
        limit = max(1, min(limit, MAX_LIMIT))
        query = self._base_query(include_deleted).where(*conditions)
        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.session.scalars(query.order_by(*order_by).limit(limit).offset(offset)).all()
        return list(rows), int(total)

    def add(self, entity: M) -> M:
        self.session.add(entity)
        self.flush()
        return entity

    def flush(self) -> None:
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(
                "La operación viola una restricción de la base de datos",
                details={"constraint": _constraint_name(exc)},
            ) from exc

    def delete_hard(self, entity: M) -> None:
        self.session.delete(entity)
        self.flush()


def _constraint_name(exc: IntegrityError) -> str:
    text = str(exc.orig)
    # Solo el tipo de restricción, nunca valores (podrían ser datos personales).
    for marker in ("UNIQUE", "FOREIGN KEY", "CHECK", "NOT NULL"):
        if marker in text.upper():
            return marker.lower().replace(" ", "_")
    return "integrity"
