from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

import tests.missions.extension  # noqa: F401 - registra la extensión de prueba
from stanley.backend.db import Database
from stanley.backend.db.migrate import upgrade
from stanley.kernel import AuditLog, Settings
from stanley.memory import MemoryEngine
from stanley.missions import MissionEngine
from stanley.missions.models import MissionCreate
from stanley.router import ModelRouter


@dataclass
class Env:
    tmp: Path
    settings: Settings
    db: Database
    audit: AuditLog
    memory: MemoryEngine
    router: ModelRouter

    def engine(self, **kw: Any) -> MissionEngine:
        engine = MissionEngine(
            self.db, self.settings, audit=self.audit, router=self.router, memory=self.memory, **kw
        )
        engine.boot()
        return engine


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Env]:
    """Entorno REAL: SQLite en disco con migraciones, memoria, Router sin proveedores."""
    settings = Settings(home=tmp_path / "home")
    settings.ensure_dirs()
    db = Database(f"sqlite:///{(tmp_path / 'stanley.db').as_posix()}")
    upgrade(db)
    audit = AuditLog(settings.audit_path)
    router = ModelRouter(settings.home / "router", audit=audit, environ={})
    yield Env(tmp_path, settings, db, audit, MemoryEngine(db, audit=audit), router)
    router.close()
    db.dispose()


@pytest.fixture
def engine(env: Env) -> Iterator[MissionEngine]:
    engine = env.engine()
    yield engine
    engine.close()


Create = Callable[..., dict[str, Any]]


@pytest.fixture
def create(engine: MissionEngine) -> Create:
    def make(objective: str, *, wait: bool = True, **kw: Any) -> dict[str, Any]:
        mission = engine.create(MissionCreate(objective=objective, **kw), actor="Stanley")
        return engine.wait(mission["id"], 60) if wait else mission

    return make


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Proyecto Python real con un secreto, una llamada insegura y una prueba que pasa."""
    root = tmp_path / "proyecto"
    (root / "tests").mkdir(parents=True)
    (root / "app.py").write_text(
        "import subprocess\n"
        'API_KEY = "sk-abcdefghijklmnopqrstuv"\n'  # pragma: allowlist secret
        "def run(c):\n    return subprocess.run(c, shell=True)\n"
        "def suma(a, b):\n    return a + b\n",
        encoding="utf-8",
    )
    (root / "tests" / "test_app.py").write_text(
        "import pathlib, sys\nsys.path.insert(0, str(pathlib.Path(__file__).parents[1]))\n"
        "from app import suma\n\ndef test_suma():\n    assert suma(2, 3) == 5\n",
        encoding="utf-8",
    )
    return root


@pytest.fixture
def prices(tmp_path: Path) -> Path:
    rng = random.Random(7)  # noqa: S311 - datos de prueba reproducibles, no criptografía
    price, rows = 100.0, ["fecha,close,volumen"]
    for i in range(150):
        price *= 1 + rng.gauss(0.0008, 0.02)
        rows.append(f"d{i},{price:.4f},{rng.randint(1000, 9000)}")
    path = tmp_path / "precios.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def by_key(mission: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {t["key"]: t for t in mission["tasks"]}
