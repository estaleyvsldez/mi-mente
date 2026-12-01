from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from stanley.backend.api import create_app
from tests.backend.conftest import API, MakeSettings, authenticate, create_project, data


def _error(response: Any) -> dict[str, Any]:
    body = response.json()
    assert set(body) == {"error", "meta"}, body
    assert body["meta"]["request_id"]
    return dict(body["error"])


def test_validation_error_is_structured_and_does_not_echo_input(client: TestClient) -> None:
    response = client.post(
        f"{API}/users", json={"username": "X", "display_name": "", "email": "secreto-no-valido"}
    )
    assert response.status_code == 422
    error = _error(response)
    assert error["code"] == "validation_error"
    fields = {tuple(e["loc"]) for e in error["details"]["errors"]}
    assert {("body", "username"), ("body", "display_name"), ("body", "email")} <= fields
    assert "secreto-no-valido" not in response.text


def test_unknown_fields_are_rejected(client: TestClient) -> None:
    response = client.post(f"{API}/projects", json={"slug": "ok", "name": "Ok", "admin": True})
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/settings/proveedor", {"value": {"api_key": "x"}}),
        (
            "/model-configs",
            {"name": "m", "provider": "p", "model_id": "x", "parameters": {"auth": {"token": "x"}}},
        ),
    ],
)
def test_secrets_cannot_be_stored(client: TestClient, path: str, payload: dict[str, Any]) -> None:
    method = client.put if path.startswith("/settings") else client.post
    response = method(f"{API}{path}", json=payload)
    assert response.status_code == 422
    assert "No se permiten secretos" in response.text


def test_invalid_timezone_and_priority(client: TestClient) -> None:
    user = data(client.post(f"{API}/users", json={"username": "abc", "display_name": "A"}))
    bad_tz = client.put(f"{API}/users/{user['id']}/profile", json={"timezone": "Marte/Base"})
    assert bad_tz.status_code == 422
    project = create_project(client)
    bad = client.post(f"{API}/projects/{project['id']}/tasks", json={"title": "t", "priority": 9})
    assert bad.status_code == 422


def test_not_found_and_method_not_allowed_are_structured(client: TestClient) -> None:
    assert _error(client.get(f"{API}/no-existe"))["code"] == "not_found"
    assert _error(client.put(f"{API}/health"))["code"] == "method_not_allowed"


def test_conflicts(client: TestClient) -> None:
    create_project(client, "dup")
    duplicate = client.post(f"{API}/projects", json={"slug": "dup", "name": "Otro"})
    assert duplicate.status_code == 409
    assert _error(duplicate)["code"] == "conflict"


def test_controlled_project_deletion(client: TestClient) -> None:
    project = create_project(client)
    task = data(client.post(f"{API}/projects/{project['id']}/tasks", json={"title": "abierta"}))
    refused = client.delete(f"{API}/projects/{project['id']}")
    assert refused.status_code == 409
    assert client.get(f"{API}/projects/{project['id']}").status_code == 200  # sigue existiendo
    done = data(client.delete(f"{API}/projects/{project['id']}", params={"cascade": "true"}))
    assert done["tasks_deleted"] == 1
    assert client.get(f"{API}/tasks/{task['id']}").status_code == 404


def test_archived_project_rejects_new_tasks(client: TestClient) -> None:
    project = create_project(client)
    client.patch(f"{API}/projects/{project['id']}", json={"status": "archived"})
    response = client.post(f"{API}/projects/{project['id']}/tasks", json={"title": "t"})
    assert response.status_code == 409


def test_run_state_machine_rejects_invalid_transitions(client: TestClient) -> None:
    run = data(client.post(f"{API}/runs", json={"kind": "build", "triggered_by": "t"}))
    assert client.patch(f"{API}/runs/{run['id']}", json={"status": "succeeded"}).status_code == 409
    client.patch(f"{API}/runs/{run['id']}", json={"status": "cancelled"})
    reopened = client.patch(f"{API}/runs/{run['id']}", json={"status": "running"})
    assert reopened.status_code == 409
    assert _error(reopened)["details"] == {"from": "cancelled", "to": "running"}


def test_run_task_must_belong_to_project(client: TestClient) -> None:
    a, b = create_project(client, "a-proj"), create_project(client, "b-proj")
    task = data(client.post(f"{API}/projects/{a['id']}/tasks", json={"title": "t"}))
    response = client.post(
        f"{API}/runs",
        json={"kind": "x1", "triggered_by": "t", "task_id": task["id"], "project_id": b["id"]},
    )
    assert response.status_code == 422


def test_database_unavailable_returns_503(client: TestClient) -> None:
    db = client.app.state.stanley.db  # type: ignore[attr-defined]

    def broken(*_: Any, **__: Any) -> Any:
        raise OperationalError("SELECT 1", {}, Exception("disco desconectado"))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(db, "new_session", broken)
        response = client.get(f"{API}/projects")
        assert response.status_code == 503
        assert _error(response)["code"] == "database_unavailable"
        assert "disco desconectado" not in response.text

        patch.setattr(db.engine, "connect", broken)  # falla la conexión real
        health = data(client.get(f"{API}/health"))
        assert health["status"] == "degraded"
        assert health["database"]["status"] == "unavailable"


def test_unhandled_errors_do_not_leak_details(make_settings: MakeSettings) -> None:
    app = create_app(make_settings())

    @app.get(f"{API}/_explota")
    def explode() -> None:
        raise RuntimeError("ruta interna C:/secreto/config.py")

    # raise_server_exceptions=False: lo que recibe un cliente real (el servidor sigue vivo)
    with TestClient(app, raise_server_exceptions=False) as client:
        authenticate(client)
        response = client.get(f"{API}/_explota")
    assert response.status_code == 500
    assert _error(response) == {
        "code": "internal_error",
        "message": "Error interno del servidor",
        "details": {},
    }
    assert "secreto" not in response.text
