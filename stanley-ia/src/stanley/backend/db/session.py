"""Motor, sesiones y transacciones.

* Una sesión por petición; ``Database.transaction()`` confirma al terminar sin errores y revierte
  ante cualquier excepción (atomicidad).
* SQLite: claves foráneas activadas, modo WAL (lecturas concurrentes) y espera ante bloqueos.
* Los errores de conexión se convierten en :class:`DatabaseUnavailableError` (HTTP 503).
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from stanley.backend.errors import DatabaseUnavailableError
from stanley.kernel.fs import create_private_file

_MEMORY_URLS = {"sqlite://", "sqlite:///:memory:"}


def _sqlite_pragmas(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.execute("PRAGMA busy_timeout = 5000")
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.close()


class Database:
    def __init__(self, url: str, *, echo: bool = False) -> None:
        self.url = url
        kwargs: dict[str, Any] = {"echo": echo, "pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
            if url in _MEMORY_URLS:
                kwargs["poolclass"] = StaticPool
            else:
                db_file = Path(url.split(":///", 1)[1])
                db_file.parent.mkdir(parents=True, exist_ok=True)
                create_private_file(db_file)  # 0600 en POSIX; SQLite replica el modo en -wal
        self.engine: Engine = create_engine(url, **kwargs)
        if url.startswith("sqlite"):
            event.listen(self.engine, "connect", _sqlite_pragmas)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    @property
    def dialect(self) -> str:
        return self.engine.dialect.name

    def new_session(self) -> Session:
        return self._sessions()

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        session = self.new_session()
        try:
            yield session
            session.commit()
        except (OperationalError, DBAPIError) as exc:
            session.rollback()
            if isinstance(exc, OperationalError) or exc.connection_invalidated:
                raise DatabaseUnavailableError(
                    "La base de datos no está disponible", details={"type": type(exc).__name__}
                ) from exc
            raise
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    def ping(self) -> float:
        """Ejecuta ``SELECT 1`` y devuelve la latencia en milisegundos."""
        start = time.perf_counter()
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except (OperationalError, DBAPIError) as exc:
            raise DatabaseUnavailableError(
                "No se pudo conectar con la base de datos", details={"type": type(exc).__name__}
            ) from exc
        return (time.perf_counter() - start) * 1000

    def dispose(self) -> None:
        self.engine.dispose()
