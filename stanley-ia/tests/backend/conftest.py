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
# Propietario de pruebas (Bloque 12: la API exige sesión). Contraseña solo para pruebas.
OWNER = "user"
OWNER_PASSWORD = "propietario-de-pruebas-2026"  # noqa: S105  # pragma: allowlist secret


def authenticate(client: TestClient, username: str = OWNER, password: str = OWNER_PASSWORD) -> str:
    """Configura el propietario si hace falta, inicia sesión y deja la sesión en el cliente."""
    status = client.get(f"{API}/auth/status").json()["data"]
    if not status["configured"]:
        created = client.post(
            f"{API}/auth/bootstrap", json={"username": username, "password": password}
        )
        assert created.status_code == 201, created.text
    response = client.post(f"{API}/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    token = str(response.json()["data"]["token"])
    client.headers["X-Stanley-Session"] = token
    return token


@pytest.fixture
def make_settings(tmp_path: Path) -> MakeSettings:
    def factory(**overrides: Any) -> BackendSettings:
        env = {
            "STANLEY_HOME": str(tmp_path / "home"),
            "STANLEY_DATABASE_URL": f"sqlite:///{(tmp_path / 'db' / 'backend.db').as_posix()}",
            "STANLEY_RATE_LIMIT_PER_MINUTE": "10000",
            "STANLEY_SCRYPT_N": "16384",  # mínimo permitido: pruebas más rápidas
        }
        env.update({k: str(v) for k, v in overrides.items()})
        return BackendSettings.load(env)

    return factory


@pytest.fixture
def client(make_settings: MakeSettings) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings())) as test_client:
        authenticate(test_client)
        yield test_client


def data(response: Any) -> Any:
    body = response.json()
    assert "data" in body, body
    return body["data"]


def create_project(client: TestClient, slug: str = "demo", **extra: Any) -> dict[str, Any]:
    response = client.post(f"{API}/projects", json={"slug": slug, "name": slug.title(), **extra})
    assert response.status_code == 201, response.text
    return dict(data(response))
