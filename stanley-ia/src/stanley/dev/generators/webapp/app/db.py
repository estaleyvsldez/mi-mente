"""Base de datos SQLite: conexiones por hilo, transacciones y migraciones seguras.

* Claves foráneas activadas y modo WAL (lecturas mientras se escribe).
* ``transaction()`` usa ``BEGIN IMMEDIATE``: dos peticiones que cambian el mismo registro a la
  vez se ordenan (p. ej. dos conductores no pueden aceptar el mismo viaje).
* Migraciones versionadas (tabla ``schema_version``). Antes de aplicar una migración sobre una
  base de datos con datos se hace **una copia de seguridad**; una migración destructiva **no se
  aplica** sin ``allow_destructive=True`` (autorización explícita).
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .esquema import Migracion


class MigrationError(RuntimeError):
    pass


def now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._local = threading.local()
        self._connections: list[sqlite3.Connection] = []
        self._lock = threading.Lock()

    def connection(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(
                self.path, timeout=10, isolation_level=None, check_same_thread=False
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA busy_timeout = 10000")
            self._local.conn = conn
            with self._lock:
                self._connections.append(conn)
        return conn

    def release(self) -> None:
        """Cierra la conexión del hilo actual.

        El servidor HTTP atiende cada petición en un hilo nuevo: sin esto, cada petición dejaría
        una conexión (y sus descriptores de archivo) abierta hasta apagar el servidor.
        """
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            return
        self._local.conn = None
        with self._lock:
            if conn in self._connections:
                self._connections.remove(conn)
        conn.close()

    def close(self) -> None:
        with self._lock:
            for conn in self._connections:
                conn.close()
            self._connections.clear()
        self._local = threading.local()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.connection()
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        return [dict(row) for row in self.connection().execute(sql, params).fetchall()]

    def one(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        row = self.connection().execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # --- migraciones ---------------------------------------------------------------------------
    def version(self) -> int:
        conn = self.connection()
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, "
            "description TEXT NOT NULL, applied TEXT NOT NULL)"
        )
        row = conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
        return int(row["v"] or 0)

    def backup(self, suffix: str) -> Path | None:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return None
        target = self.path.with_name(f"{self.path.name}.{suffix}.bak")
        destination = sqlite3.connect(target)
        try:
            self.connection().backup(destination)
        finally:
            destination.close()
        return target

    def migrate(
        self, migrations: Sequence[Migracion], *, allow_destructive: bool = False
    ) -> list[int]:
        current = self.version()
        pending = [m for m in sorted(migrations, key=lambda m: m.version) if m.version > current]
        blocked = [m.version for m in pending if m.destructive and not allow_destructive]
        if blocked:
            raise MigrationError(
                f"Las migraciones {blocked} son destructivas: requieren autorización explícita "
                "(allow_destructive=True); antes se hace copia de seguridad"
            )
        applied = []
        has_data = current > 0
        for migration in pending:
            if has_data:
                self.backup(f"v{current}")
            with self.transaction() as conn:
                for statement in migration.statements:
                    conn.execute(statement)
                conn.execute(
                    "INSERT INTO schema_version (version, description, applied) VALUES (?, ?, ?)",
                    (migration.version, migration.description, now()),
                )
            applied.append(migration.version)
            current, has_data = migration.version, True
        return applied
