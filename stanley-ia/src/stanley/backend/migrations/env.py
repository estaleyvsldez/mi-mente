"""Entorno de Alembic para el backend de STANLEY.

Usa la conexión que le pasa :mod:`stanley.backend.db.migrate` (``config.attributes["connection"]``).
Si se ejecuta con la CLI de Alembic, toma la URL de ``STANLEY_DATABASE_URL`` / ``STANLEY_HOME``.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import Connection, create_engine

from stanley.backend.db import models  # noqa: F401 - registra las tablas en Base.metadata
from stanley.backend.db.base import Base

config = context.config
target_metadata = Base.metadata


def _include_object(obj: object, name: str | None, type_: str, *_: object) -> bool:
    """El índice FTS5 de la memoria (``memory_fts*``) se crea a mano en ``0002_memoria``: la
    autogeneración no debe intentar borrarlo."""
    return not (type_ == "table" and (name or "").startswith("memory_fts"))


def _configure(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=_include_object,
        render_as_batch=connection.dialect.name == "sqlite",  # ALTER TABLE seguro en SQLite
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    from stanley.backend.config import BackendSettings

    return BackendSettings.load().database_url


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _configure(connection)
        return
    engine = create_engine(_url())
    with engine.connect() as conn:
        _configure(conn)
        conn.commit()
    engine.dispose()


if context.is_offline_mode():
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    run_migrations_online()
