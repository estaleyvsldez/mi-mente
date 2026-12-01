"""Almacén propio de STANLEY CYBER (``STANLEY_HOME/cyber/cyber.db``).

Reutiliza el ``DocumentStore`` del núcleo (SQLite) para que el módulo sea independiente del backend:
puede usarse desde la CLI, desde el backend o, en el futuro, desde otro proceso.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stanley.cyber.models import Authorization
from stanley.kernel import Document, SQLiteStore

AUTHORIZATIONS = "cyber.authorizations"
RUNS = "cyber.runs"
FINDINGS = "cyber.findings"
KNOWLEDGE = "cyber.kb"


class CyberStore:
    def __init__(self, path: Path | str) -> None:
        self._db = SQLiteStore(path)

    def close(self) -> None:
        self._db.close()

    # --- autorizaciones -------------------------------------------------------------------------
    def save_authorization(self, authorization: Authorization) -> None:
        self._db.put(AUTHORIZATIONS, authorization.id, authorization.to_dict())

    def get_authorization(self, authorization_id: str) -> Authorization | None:
        doc = self._db.get(AUTHORIZATIONS, authorization_id)
        return None if doc is None else Authorization.from_dict(doc.data)

    def list_authorizations(self, limit: int = 100) -> list[Authorization]:
        return [Authorization.from_dict(d.data) for d in self._db.find(AUTHORIZATIONS, limit=limit)]

    # --- ejecuciones y hallazgos ----------------------------------------------------------------
    def save_run(self, run_id: str, data: dict[str, Any]) -> None:
        self._db.put(RUNS, run_id, data)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        doc = self._db.get(RUNS, run_id)
        return None if doc is None else doc.data

    def list_runs(self, limit: int = 50, **where: str | None) -> list[dict[str, Any]]:
        return [d.data for d in self._db.find(RUNS, _clean(where), limit=limit)]

    def save_finding(self, finding_id: str, data: dict[str, Any]) -> None:
        self._db.put(FINDINGS, finding_id, data)

    def get_finding(self, finding_id: str) -> dict[str, Any] | None:
        doc = self._db.get(FINDINGS, finding_id)
        return None if doc is None else doc.data

    def list_findings(self, limit: int = 500, **where: str | None) -> list[dict[str, Any]]:
        return [d.data for d in self._db.find(FINDINGS, _clean(where), limit=limit)]

    # --- conocimiento ---------------------------------------------------------------------------
    def put_knowledge(self, key: str, data: dict[str, Any]) -> None:
        self._db.put(KNOWLEDGE, key, data)

    def get_knowledge(self, key: str) -> dict[str, Any] | None:
        doc = self._db.get(KNOWLEDGE, key)
        return None if doc is None else doc.data

    def list_knowledge(self, limit: int = 1000, **where: str | None) -> list[Document]:
        return self._db.find(KNOWLEDGE, _clean(where), limit=limit, newest_first=False)


def _clean(where: dict[str, str | None]) -> dict[str, str]:
    return {key: value for key, value in where.items() if value is not None}
