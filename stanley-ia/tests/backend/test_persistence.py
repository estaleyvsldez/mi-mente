from __future__ import annotations

from datetime import UTC
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from stanley.backend.api import create_app
from stanley.backend.db import Database
from stanley.backend.db.migrate import current_revision, downgrade, head_revision, upgrade
from stanley.backend.db.models import Project, Task
from stanley.backend.schemas.projects import ProjectCreate
from stanley.backend.services.context import RequestContext
from stanley.backend.services.projects import ProjectService
from tests.backend.conftest import API, MakeSettings, authenticate, create_project, data


def test_data_survives_restart(make_settings: MakeSettings) -> None:
    settings = make_settings()
    with TestClient(create_app(settings)) as first:
        authenticate(first)
        project = create_project(first, "persistente")
        first.post(f"{API}/projects/{project['id']}/tasks", json={"title": "sobrevivir"})
        first.put(f"{API}/settings/arranques", json={"value": 1})

    with TestClient(create_app(settings)) as second:  # nuevo proceso lógico, misma BD
        authenticate(second)
        again = data(second.get(f"{API}/projects/{project['id']}"))
        assert again == project
        tasks = data(second.get(f"{API}/projects/{project['id']}/tasks"))
        assert [t["title"] for t in tasks] == ["sobrevivir"]
        assert data(second.get(f"{API}/settings/arranques"))["value"] == 1
        events = data(second.get(f"{API}/system/events"))
        assert [e["kind"] for e in events] == ["startup", "shutdown", "startup"]


def _create_then_fail(db: Database) -> None:
    with db.transaction() as session:
        ProjectService(session, RequestContext()).create(ProjectCreate(slug="fantasma", name="F"))
        raise RuntimeError("fallo a mitad de la operación")


def test_transaction_rolls_back_on_error(make_settings: MakeSettings) -> None:
    db = Database(make_settings().database_url)
    upgrade(db)
    with pytest.raises(RuntimeError, match="a mitad"):
        _create_then_fail(db)
    with db.transaction() as session:
        assert session.scalars(select(Project)).all() == []
    db.dispose()


def _insert(db: Database, entity: object) -> None:
    with db.transaction() as session:
        session.add(entity)
        session.flush()


def test_database_constraints_are_enforced(make_settings: MakeSettings) -> None:
    db = Database(make_settings().database_url)
    upgrade(db)
    orphan = Task(project_id="00000000-0000-0000-0000-000000000000", title="huérfana")
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _insert(db, orphan)
    project = Project(slug="p", name="P")
    _insert(db, project)
    with pytest.raises(IntegrityError, match="CHECK"):
        _insert(db, Task(project_id=project.id, title="t", priority=0))
    db.dispose()


def test_migrations_up_and_down(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    assert current_revision(db) is None
    upgrade(db)
    assert current_revision(db) == head_revision()
    downgrade(db, "base")
    assert current_revision(db) is None
    upgrade(db)
    assert current_revision(db) == head_revision()
    db.dispose()


def test_timestamps_are_utc_aware(make_settings: MakeSettings) -> None:
    db = Database(make_settings().database_url)
    upgrade(db)
    with db.transaction() as session:
        session.add(Project(slug="tz", name="TZ"))
    with db.transaction() as session:
        project = session.scalars(select(Project)).one()
        assert project.created_at.tzinfo is not None
        assert project.created_at.utcoffset() == UTC.utcoffset(None)
    db.dispose()


def test_startup_fails_if_schema_outdated_without_auto_migrate(make_settings: MakeSettings) -> None:
    settings = make_settings(STANLEY_AUTO_MIGRATE="0")
    with (
        pytest.raises(Exception, match="stanley backend migrate"),
        TestClient(create_app(settings)),
    ):
        pass
