from __future__ import annotations

from fastapi.testclient import TestClient

from tests.backend.conftest import API, create_project, data


def test_users_and_profiles_crud(client: TestClient) -> None:
    response = client.post(
        f"{API}/users", json={"username": "stanley", "display_name": "Stanley", "role": "owner"}
    )
    assert response.status_code == 201
    user = data(response)
    assert data(client.get(f"{API}/users/{user['id']}"))["username"] == "stanley"

    updated = data(client.patch(f"{API}/users/{user['id']}", json={"display_name": "S."}))
    assert updated["display_name"] == "S."

    profile = {"language": "es", "timezone": "Europe/Madrid", "preferences": {"tema": "oscuro"}}
    assert client.put(f"{API}/users/{user['id']}/profile", json=profile).status_code == 200
    stored = data(client.get(f"{API}/users/{user['id']}/profile"))
    assert stored["timezone"] == "Europe/Madrid"
    assert stored["preferences"] == {"tema": "oscuro"}

    assert data(client.delete(f"{API}/users/{user['id']}"))["mode"] == "soft"
    assert client.get(f"{API}/users/{user['id']}").status_code == 404
    assert [u["username"] for u in data(client.get(f"{API}/users"))] == ["user"]  # propietario


def test_projects_crud_pagination_and_filters(client: TestClient) -> None:
    ids = [create_project(client, f"p-{i}")["id"] for i in range(5)]
    response = client.get(f"{API}/projects", params={"limit": 2, "offset": 1})
    meta = response.json()["meta"]
    assert (meta["total"], meta["limit"], meta["offset"]) == (5, 2, 1)
    assert [p["slug"] for p in data(response)] == ["p-1", "p-2"]

    client.patch(f"{API}/projects/{ids[0]}", json={"status": "paused"})
    paused = data(client.get(f"{API}/projects", params={"status": "paused"}))
    assert [p["id"] for p in paused] == [ids[0]]

    assert data(client.delete(f"{API}/projects/{ids[4]}"))["deleted"] is True
    assert client.get(f"{API}/projects/{ids[4]}").status_code == 404
    assert client.get(f"{API}/projects").json()["meta"]["total"] == 4


def test_tasks_crud(client: TestClient) -> None:
    project = create_project(client)
    base = f"{API}/projects/{project['id']}/tasks"
    task = data(client.post(base, json={"title": "Diseñar API", "priority": 2}))
    client.post(base, json={"title": "Otra", "priority": 5})
    assert task["status"] == "pending"

    listed = data(client.get(base))
    assert [t["priority"] for t in listed] == [2, 5]  # ordenadas por prioridad

    done = data(client.patch(f"{API}/tasks/{task['id']}", json={"status": "done"}))
    assert done["status"] == "done"
    assert [t["title"] for t in data(client.get(base, params={"status": "done"}))] == [
        "Diseñar API"
    ]
    client.delete(f"{API}/tasks/{task['id']}")
    assert client.get(f"{API}/tasks/{task['id']}").status_code == 404


def test_runs_results_and_state_machine(client: TestClient) -> None:
    project = create_project(client)
    task = data(client.post(f"{API}/projects/{project['id']}/tasks", json={"title": "Probar"}))
    run = data(
        client.post(
            f"{API}/runs",
            json={
                "kind": "tests",
                "triggered_by": "stanley",
                "task_id": task["id"],
                "parameters": {"suite": "unit"},
            },
        )
    )
    assert run["project_id"] == project["id"]  # derivado de la tarea
    assert run["status"] == "queued"

    running = data(client.patch(f"{API}/runs/{run['id']}", json={"status": "running"}))
    assert running["started_at"] is not None
    client.post(f"{API}/runs/{run['id']}/results", json={"name": "a", "outcome": "pass"})
    client.post(
        f"{API}/runs/{run['id']}/results",
        json={"name": "b", "outcome": "fail", "message": "esperado 2", "value": {"got": 3}},
    )
    finished = data(
        client.patch(f"{API}/runs/{run['id']}", json={"status": "failed", "exit_code": 1})
    )
    assert finished["finished_at"] is not None
    assert finished["exit_code"] == 1

    results = data(client.get(f"{API}/runs/{run['id']}/results"))
    assert [(r["name"], r["outcome"]) for r in results] == [("a", "pass"), ("b", "fail")]
    by_project = data(client.get(f"{API}/runs", params={"project_id": project["id"]}))
    assert [r["id"] for r in by_project] == [run["id"]]


def test_settings_upsert_and_delete(client: TestClient) -> None:
    created = client.put(f"{API}/settings/ui.language", json={"value": "es"})
    assert created.status_code == 201
    updated = client.put(f"{API}/settings/ui.language", json={"value": "en", "description": "d"})
    assert updated.status_code == 200
    assert data(client.get(f"{API}/settings/ui.language"))["value"] == "en"
    client.put(f"{API}/settings/limits", json={"value": {"max": 3, "lista": [1, 2]}})
    assert data(client.get(f"{API}/settings/limits"))["value"] == {"max": 3, "lista": [1, 2]}
    client.delete(f"{API}/settings/ui.language")
    assert client.get(f"{API}/settings/ui.language").status_code == 404


def test_model_configs_crud(client: TestClient) -> None:
    payload = {
        "name": "general-barato",
        "provider": "ejemplo",
        "model_id": "modelo-x",
        "parameters": {"temperature": 0.2},
    }
    config = data(client.post(f"{API}/model-configs", json=payload))
    assert config["enabled"] is False  # no se conecta ningún modelo en este bloque
    enabled = data(client.patch(f"{API}/model-configs/{config['id']}", json={"enabled": True}))
    assert enabled["enabled"] is True
    assert len(data(client.get(f"{API}/model-configs"))) == 1
    client.delete(f"{API}/model-configs/{config['id']}")
    assert client.get(f"{API}/model-configs/{config['id']}").status_code == 404


def test_activity_log_records_every_mutation(client: TestClient) -> None:
    project = create_project(client)
    client.patch(f"{API}/projects/{project['id']}", json={"name": "Nuevo nombre"})
    client.delete(f"{API}/projects/{project['id']}")
    entries = data(
        client.get(f"{API}/activity", params={"entity_type": "project", "entity_id": project["id"]})
    )
    assert [e["action"] for e in entries] == ["delete", "update", "create"]
    assert entries[1]["details"] == {"fields": ["name"]}  # nombres de campos, nunca valores
    assert all(e["request_id"] for e in entries)


def test_run_created_running_starts_at_creation(client: TestClient) -> None:
    run = data(
        client.post(f"{API}/runs", json={"kind": "x1", "triggered_by": "t", "status": "running"})
    )
    assert run["started_at"] == run["created_at"]
