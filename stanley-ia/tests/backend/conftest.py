from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from stanley.backend.api import create_app
from stanley.backend.config import BackendSettings

API = "/api/v1"
MakeSettings = Callable[..., BackendSettings]


@pytest.fixture
def make_settings(tmp_path: Path) -> MakeSettings:
    def factory(**overrides: Any) -> BackendSettings:
        env = {
            "STANLEY_HOME": str(tmp_path / "home"),
            "STANLEY_DATABASE_URL": f"sqlite:///{(tmp_path / 'db' / 'backend.db').as_posix()}",
            "STANLEY_RATE_LIMIT_PER_MINUTE": "10000",
        }
        env.update({k: str(v) for k, v in overrides.items()})
        return BackendSettings.load(env)

    return factory


@pytest.fixture
def client(make_settings: MakeSettings) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings())) as test_client:
        yield test_client


def data(response: Any) -> Any:
    body = response.json()
    assert "data" in body, body
    return body["data"]


def create_project(client: TestClient, slug: str = "demo", **extra: Any) -> dict[str, Any]:
    response = client.post(f"{API}/projects", json={"slug": slug, "name": slug.title(), **extra})
    assert response.status_code == 201, response.text
    return dict(data(response))
