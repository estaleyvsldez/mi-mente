"""Dependencias de FastAPI.

IMPORTANTE (comprobado en FastAPI 0.165): el código de salida de una dependencia con ``yield`` se
ejecuta DESPUÉS de enviar la respuesta. Por eso las transacciones NO se confirman en una
dependencia: cada endpoint usa ``with uow.transaction() as session:`` y el commit ocurre antes de
construir la respuesta. Así, un fallo al guardar nunca produce un falso 2xx.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Query, Request
from sqlalchemy.orm import Session

from stanley.backend.api.state import AppState
from stanley.backend.repositories import MAX_LIMIT
from stanley.backend.services.context import RequestContext
from stanley.kernel.actors import is_human


def get_state(request: Request) -> AppState:
    state: AppState = request.app.state.stanley
    return state


@dataclass
class UnitOfWork:
    state: AppState
    ctx: RequestContext

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        with self.state.db.transaction() as session:
            yield session


def get_uow(request: Request, state: Annotated[AppState, Depends(get_state)]) -> UnitOfWork:
    ctx = RequestContext(actor="api", request_id=getattr(request.state, "request_id", None))
    return UnitOfWork(state, ctx)


@dataclass(frozen=True)
class Pagination:
    limit: int
    offset: int


def get_pagination(
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT, description="Máximo de elementos")] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000, description="Elementos a saltar")] = 0,
) -> Pagination:
    return Pagination(limit, offset)


UoW = Annotated[UnitOfWork, Depends(get_uow)]
Page = Annotated[Pagination, Depends(get_pagination)]
State = Annotated[AppState, Depends(get_state)]


def get_actor(
    request: Request,
    declared: Annotated[
        str | None,
        Header(alias="X-Stanley-Actor", max_length=100, description="Quién actúa (ver docs)"),
    ] = None,
) -> str:
    """Quién hace la petición.

    * Con sesión iniciada (Bloque 12): **la persona de la sesión**. La cabecera
      ``X-Stanley-Actor`` solo puede *rebajar* la identidad a un actor no humano (``ai``,
      ``agent:<id>``…) para marcar que la petición la origina un modelo; nunca suplantar a otra
      persona ni elevar privilegios.
    * Sin cuentas configuradas (modo local, solo desde este equipo): la cabecera o ``user``.
    """
    name = (declared or "").strip()
    identity = getattr(request.state, "identity", None)
    if identity is None:
        return name or "user"
    if name and not is_human(name):
        return name
    actor: str = identity.actor
    return actor


Actor = Annotated[str, Depends(get_actor)]
