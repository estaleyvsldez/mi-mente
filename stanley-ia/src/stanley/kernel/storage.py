"""Almacenamiento persistente de documentos JSON.

``DocumentStore`` es la interfaz estable. ``SQLiteStore`` la implementa con la biblioteca estándar
(decisión D3 del Bloque 3). Cuando exista el backend, un ``PostgresStore`` implementará la misma
interfaz (``jsonb``) y los datos se migrarán con un script.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from stanley.kernel.errors import StorageError
from stanley.kernel.fs import create_private_file
from stanley.kernel.ids import utc_now

Scalar = str | int | float | bool | None
_NAME = re.compile(r"^[a-z][a-z0-9_.]{0,62}$")
_FIELD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")

#: Migraciones en orden. Nunca se edita una ya publicada: se añade una nueva.
MIGRATIONS: tuple[str, ...] = (
    """
    CREATE TABLE documents (
        collection TEXT NOT NULL,
        id TEXT NOT NULL,
        data TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (collection, id)
    );
    CREATE INDEX idx_documents_collection_created ON documents (collection, created_at);
    """,
)


@dataclass(frozen=True)
class Document:
    collection: str
    id: str
    data: dict[str, Any]
    created_at: str
    updated_at: str


@runtime_checkable
class DocumentStore(Protocol):
    def put(self, collection: str, doc_id: str, data: Mapping[str, Any]) -> Document: ...

    def get(self, collection: str, doc_id: str) -> Document | None: ...

    def find(
        self,
        collection: str,
        where: Mapping[str, Scalar] | None = None,
        *,
        limit: int = 100,
        newest_first: bool = True,
    ) -> list[Document]: ...

    def delete(self, collection: str, doc_id: str) -> bool: ...

    def close(self) -> None: ...


def _check_name(kind: str, value: str, pattern: re.Pattern[str]) -> None:
    if not pattern.fullmatch(value):
        raise StorageError(f"{kind} inválido: {value!r}")


class SQLiteStore:
    """Implementación SQLite. Usa ``":memory:"`` como ruta para pruebas."""

    def __init__(self, path: Path | str) -> None:
        target = str(path)
        if target != ":memory:":
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            create_private_file(Path(target))  # 0600 en POSIX antes de que SQLite la abra
        self._lock = threading.Lock()
        try:
            self._conn = sqlite3.connect(target, check_same_thread=False)
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._migrate()
        except sqlite3.Error as exc:
            raise StorageError(f"No se pudo abrir la base de datos {target}: {exc}") from exc

    @property
    def schema_version(self) -> int:
        row = self._conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
        return int(row[0] or 0)

    def _migrate(self) -> None:
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_version "
                "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
        current = self.schema_version
        for version, script in enumerate(MIGRATIONS, start=1):
            if version <= current:
                continue
            with self._conn:
                for statement in filter(None, (s.strip() for s in script.split(";"))):
                    self._conn.execute(statement)
                self._conn.execute(
                    "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (version, utc_now().isoformat()),
                )

    def put(self, collection: str, doc_id: str, data: Mapping[str, Any]) -> Document:
        _check_name("Colección", collection, _NAME)
        if not doc_id:
            raise StorageError("El identificador del documento no puede estar vacío")
        try:
            payload = json.dumps(dict(data), ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise StorageError(f"El documento no es serializable a JSON: {exc}") from exc
        now = utc_now().isoformat()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO documents (collection, id, data, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (collection, id) DO UPDATE SET data = excluded.data, "
                "updated_at = excluded.updated_at",
                (collection, doc_id, payload, now, now),
            )
        stored = self.get(collection, doc_id)
        assert stored is not None  # recién escrito  # noqa: S101
        return stored

    def get(self, collection: str, doc_id: str) -> Document | None:
        _check_name("Colección", collection, _NAME)
        with self._lock:
            row = self._conn.execute(
                "SELECT collection, id, data, created_at, updated_at FROM documents "
                "WHERE collection = ? AND id = ?",
                (collection, doc_id),
            ).fetchone()
        return None if row is None else _to_document(row)

    def find(
        self,
        collection: str,
        where: Mapping[str, Scalar] | None = None,
        *,
        limit: int = 100,
        newest_first: bool = True,
    ) -> list[Document]:
        _check_name("Colección", collection, _NAME)
        if not 1 <= limit <= 10_000:
            raise StorageError("limit debe estar entre 1 y 10000")
        clauses = ["collection = ?"]
        params: list[Any] = [collection]
        for field_name, value in (where or {}).items():
            _check_name("Campo", field_name, _FIELD)
            clauses.append("json_extract(data, ?) IS ?")
            params.extend([f"$.{field_name}", value])
        order = "DESC" if newest_first else "ASC"
        sql = (
            "SELECT collection, id, data, created_at, updated_at FROM documents WHERE "  # noqa: S608
            + " AND ".join(clauses)
            + f" ORDER BY created_at {order}, rowid {order} LIMIT ?"
        )
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [_to_document(row) for row in rows]

    def delete(self, collection: str, doc_id: str) -> bool:
        _check_name("Colección", collection, _NAME)
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "DELETE FROM documents WHERE collection = ? AND id = ?", (collection, doc_id)
            )
        return cursor.rowcount > 0

    def close(self) -> None:
        self._conn.close()


def _to_document(row: tuple[Any, ...]) -> Document:
    collection, doc_id, data, created_at, updated_at = row
    return Document(
        str(collection), str(doc_id), json.loads(data), str(created_at), str(updated_at)
    )
