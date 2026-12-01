from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from stanley.backend.db import Database
from stanley.backend.db.migrate import upgrade
from stanley.computer import ComputerEngine, StepSpec, TaskCreate
from stanley.kernel import AuditLog, Settings
from stanley.security import SecurityEngine


@dataclass
class Env:
    tmp: Path
    settings: Settings
    db: Database
    audit: AuditLog
    security: SecurityEngine

    def engine(self, **kw: Any) -> ComputerEngine:
        engine = ComputerEngine(self.db, self.settings, self.security, audit=self.audit, **kw)
        engine.boot()
        return engine


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Env]:
    """Entorno REAL: SQLite en disco con migraciones y Security Engine (sandbox real)."""
    settings = Settings(home=tmp_path / "home")
    settings.ensure_dirs()
    db = Database(f"sqlite:///{(tmp_path / 'stanley.db').as_posix()}")
    upgrade(db)
    audit = AuditLog(settings.audit_path)
    security = SecurityEngine(db, audit, sandbox_dir=settings.home / "sandbox")
    yield Env(tmp_path, settings, db, audit, security)
    db.dispose()


@pytest.fixture
def engine(env: Env) -> Iterator[ComputerEngine]:
    engine = env.engine(extra_roots=[])
    yield engine
    engine.close()


Run = Callable[..., dict[str, Any]]


@pytest.fixture
def run(engine: ComputerEngine) -> Run:
    """Crea una tarea con pasos explícitos y espera a que se detenga."""

    def make(
        *steps: dict[str, Any], actor: str = "ana", timeout: float = 60, **kw: Any
    ) -> dict[str, Any]:
        data = TaskCreate(
            objective=kw.pop("objective", "Prueba"),
            steps=[StepSpec(**s) for s in steps] if steps else None,
            **kw,
        )
        task = engine.create(data, actor=actor)
        return engine.wait(task["id"], timeout)

    return make


def step(title: str, action: str, **params: Any) -> dict[str, Any]:
    return {"title": title, "action": action, "params": params}
