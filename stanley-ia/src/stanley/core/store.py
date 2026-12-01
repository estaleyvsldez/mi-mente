"""Almacén de STANLEY CORE (``STANLEY_HOME/core/core.db``, DocumentStore del núcleo)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stanley.kernel import SQLiteStore

MISSIONS = "core.missions"


class CoreStore:
    def __init__(self, path: Path) -> None:
        self._db = SQLiteStore(path)

    def save(self, mission: dict[str, Any]) -> None:
        self._db.put(MISSIONS, mission["id"], mission)

    def get(self, mission_id: str) -> dict[str, Any] | None:
        doc = self._db.get(MISSIONS, mission_id)
        return None if doc is None else doc.data

    def list(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        where = {"status": status} if status else None
        return [d.data for d in self._db.find(MISSIONS, where, limit=limit)]

    def close(self) -> None:
        self._db.close()
