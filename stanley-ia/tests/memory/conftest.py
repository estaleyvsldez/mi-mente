from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from stanley.backend.db import Database
from stanley.backend.db.migrate import upgrade
from stanley.backend.db.models import Project, Task, TaskStatus
from stanley.kernel import AuditLog
from stanley.memory import MemoryEngine
from stanley.memory.schemas import MemoryCreate


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    """Base de datos SQLite REAL en disco, con las migraciones del backend aplicadas."""
    database = Database(f"sqlite:///{(tmp_path / 'stanley.db').as_posix()}")
    upgrade(database)
    yield database
    database.dispose()


@pytest.fixture
def engine(db: Database, tmp_path: Path) -> MemoryEngine:
    return MemoryEngine(db, audit=AuditLog(tmp_path / "audit.jsonl"))


Store = Callable[..., dict[str, Any]]


@pytest.fixture
def store(engine: MemoryEngine) -> Store:
    def save(content: str, actor: str = "Stanley", **kw: Any) -> dict[str, Any]:
        return engine.store(MemoryCreate(content=content, **kw), actor=actor)

    return save


@pytest.fixture
def project(db: Database) -> dict[str, str]:
    with db.transaction() as session:
        p = Project(slug="stanley-web", name="STANLEY Web", description="Interfaz web")
        session.add(p)
        session.flush()
        session.add(Task(project_id=p.id, title="Diseñar la pantalla de memoria"))
        session.add(Task(project_id=p.id, title="Tarea hecha", status=TaskStatus.DONE))
        return {"id": p.id, "name": p.name}
