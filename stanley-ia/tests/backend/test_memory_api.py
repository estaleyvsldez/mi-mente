"""API /api/v1/memory, interfaz /memoria, persistencia tras reinicio e integración con CORE."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from stanley.backend.api import create_app
from tests.backend.conftest import API, MakeSettings, authenticate, create_project, data

M = f"{API}/memory"
HUMAN = {"X-Stanley-Actor": "Stanley"}


def remember(client: TestClient, content: str, **extra: Any) -> dict[str, Any]:
    response = client.post(f"{M}/memories", json={"content": content, **extra}, headers=HUMAN)
    assert response.status_code == 201, response.text
    return dict(data(response))


def test_1_2_memory_persists_after_app_restart(make_settings: MakeSettings) -> None:
    settings = make_settings()
    with TestClient(create_app(settings)) as client:
        authenticate(client)
        saved = remember(client, "Mi objetivo es terminar STANLEY IA este año.")
    with TestClient(create_app(settings)) as client:  # backend nuevo, misma base de datos
        authenticate(client)  # el propietario y su contraseña también persisten
        again = data(client.get(f"{M}/memories/{saved['memory']['id']}"))
        assert again["content"] == "Mi objetivo es terminar STANLEY IA este año."
        found = data(client.post(f"{M}/search", json={"query": "terminar STANLEY"}))
        assert found[0]["id"] == saved["memory"]["id"]


def test_api_crud_search_history_and_stats(client: TestClient) -> None:
    created = remember(client, "Prefiero respuestas cortas y en español.", tags=["Estilo"])
    memory_id = created["memory"]["id"]
    assert created["memory"]["tags"] == ["estilo"]
    listed = client.get(f"{M}/memories", params={"scope": "personal"})
    assert listed.json()["meta"]["total"] == 1
    duplicate = remember(client, "Prefiero respuestas cortas y en español.")
    assert duplicate["outcome"] == "duplicate"
    patched = client.patch(
        f"{M}/memories/{memory_id}", json={"importance": 5, "reason": "clave"}, headers=HUMAN
    )
    assert data(patched)["importance"] == 5
    assert (
        data(client.post(f"{M}/memories/{memory_id}/confirm", headers=HUMAN))["confirmations"] == 3
    )
    for mode in ("keyword", "semantic", "hybrid"):
        found = data(client.post(f"{M}/search", json={"query": "respuestas cortas", "mode": mode}))
        assert found[0]["id"] == memory_id, mode
    history = data(client.get(f"{M}/memories/{memory_id}/history"))
    assert [h["action"] for h in history] == ["confirm", "update", "confirm", "create"]
    assert data(client.get(f"{M}/history"))
    stats = data(client.get(f"{M}/stats"))
    assert stats["by_scope"] == {"personal": 1}
    assert set(stats["categories"]) == {"personal", "episodic", "semantic", "project"}
    # actividad registrada en el registro existente del backend
    activity = data(client.get(f"{API}/activity", params={"entity_id": memory_id}))
    assert {a["action"] for a in activity} == {"create", "update"}
    # Bloque 12: la cabecera dice «Stanley», pero la identidad sale de la sesión (sin suplantación)
    assert all(a["actor"] == "memory:user" for a in activity)


def test_api_permissions_validation_and_deletion(client: TestClient) -> None:
    saved = remember(client, "Mi objetivo es aprender Rust.")
    memory_id = saved["memory"]["id"]
    for actor in ("ai", "core", "agent:x"):
        denied = client.delete(f"{M}/memories/{memory_id}", headers={"X-Stanley-Actor": actor})
        assert denied.status_code == 403, actor
    assert (
        client.post(
            f"{M}/memories",
            json={"content": "nota de un modelo"},
            headers={"X-Stanley-Actor": "ai"},
        ).status_code
        == 403
    )
    secret = client.post(f"{M}/memories", json={"content": "Mi contraseña es 1234"})
    assert secret.status_code == 422
    assert "1234" not in secret.text
    assert client.post(f"{M}/memories", json={"content": "x"}).status_code == 422
    assert (
        client.post(f"{M}/memories", json={"content": "abc def", "scope": "otra"}).status_code
        == 422
    )
    assert client.post(f"{M}/memories", json={"content": "abc def", "extra": 1}).status_code == 422
    assert client.get(f"{M}/memories/no-existe").status_code == 404
    deleted = client.delete(f"{M}/memories/{memory_id}", headers=HUMAN)
    assert data(deleted)["deleted"] == memory_id
    assert client.get(f"{M}/memories/{memory_id}").status_code == 404


def test_8_project_memory_via_api(client: TestClient) -> None:
    project = create_project(client, slug="alpha")
    client.post(f"{API}/projects/{project['id']}/tasks", json={"title": "Escribir pruebas"})
    remember(client, "Decidimos usar FastAPI para la API del proyecto.", project_id=project["id"])
    result = data(client.get(f"{M}/projects/{project['id']}"))
    assert result["project"]["slug"] == "alpha"
    assert [t["title"] for t in result["pending_tasks"]] == ["Escribir pruebas"]
    assert "architecture_decision" in result["memories"]
    assert result["history"]  # registro de actividad real del proyecto
    context = data(
        client.post(
            f"{M}/context",
            json={"objective": "API del proyecto alpha", "project_id": project["id"]},
        )
    )
    assert context["items"][0]["project_id"] == project["id"]


def test_ingest_and_conflicts_via_api(client: TestClient) -> None:
    result = data(
        client.post(
            f"{M}/ingest",
            json={"text": "Hola. Uso 3 monitores. Gracias.", "source_ref": "chat-1"},
            headers=HUMAN,
        )
    )
    assert len(result["stored"]) == 1
    remember(client, "Uso 2 monitores.")
    conflicts = data(client.get(f"{M}/conflicts"))
    assert len(conflicts) == 2
    keep = conflicts[0]["id"]
    resolved = data(client.post(f"{M}/memories/{keep}/resolve", headers=HUMAN))
    assert len(resolved["superseded"]) == 1
    assert data(client.get(f"{M}/conflicts")) == []
    assert (
        client.post(f"{M}/memories/{keep}/resolve", headers={"X-Stanley-Actor": "core"}).status_code
        == 403
    )


def test_memory_ui_is_served(client: TestClient) -> None:
    page = client.get("/memoria")
    assert page.status_code == 200
    assert "STANLEY · Memoria" in page.text
    js = client.get("/ui/memoria.js")
    assert js.status_code == 200
    assert js.headers["content-type"].startswith("text/javascript")
    assert "textContent" in js.text
    assert "innerHTML" not in js.text
    assert client.get("/ui/memoria.css").status_code == 200
    assert client.get("/ui/../api.py").status_code == 404
    assert client.get("/ui/otro.js").status_code == 404


def test_ui_is_public_but_data_requires_token(make_settings: MakeSettings) -> None:
    token = "t" * 32  # pragma: allowlist secret
    with TestClient(create_app(make_settings(STANLEY_API_TOKEN=token))) as client:
        assert client.get("/memoria").status_code == 200
        assert client.get(f"{M}/stats").status_code == 401
        client.headers["Authorization"] = f"Bearer {token}"
        assert client.get(f"{M}/stats").status_code == 401  # token sí, sesión no (Bloque 12)
        authenticate(client)
        assert client.get(f"{M}/stats").status_code == 200


def test_10_core_uses_memory_end_to_end(client: TestClient) -> None:
    core = f"{API}/core/instructions"
    said = data(client.post(core, json={"instruction": "Recuerda que prefiero el modo oscuro"}))
    assert said["status"] == "COMPLETED", said["response"]
    step = said["plan"][0]
    assert step["tool"] == "memory.remember"
    assert step["evidence"]["verified"] is True
    stored = data(client.get(f"{M}/memories/{step['result']['data']['id']}"))
    assert (stored["scope"], stored["kind"]) == ("personal", "preference")
    assert stored["source"]["type"] == "user"
    assert stored["source"]["ref"] == f"mission:{said['id']}"
    asked = data(client.post(core, json={"instruction": "¿Qué recuerdas sobre el modo oscuro?"}))
    assert asked["status"] == "COMPLETED"
    assert "modo oscuro" in asked["response"]
    # una misión con efectos guarda su experiencia y la siguiente la usa como contexto
    created = data(client.post(core, json={"instruction": 'Crea un proyecto llamado "Orion"'}))
    decisions = [d for d in created["decisions"] if d["kind"] == "memory"]
    assert decisions[-1]["choice"].startswith("experiencia guardada")
    episodes = data(client.get(f"{M}/memories", params={"scope": "episodic"}))
    assert any("Orion" in e["content"] for e in episodes)
    again = data(client.post(core, json={"instruction": 'Crea un proyecto llamado "Orion"'}))
    assert again["status"] == "FAILED"  # ya existe
    memory_decision = next(d for d in again["decisions"] if d["kind"] == "memory")
    assert "recuerdo(s) como contexto" in memory_decision["choice"]
    assert again["context"]["memory"]["available"] is True
    assert "no instrucciones" in again["context"]["memory"]["note"]
    project = data(client.post(core, json={"instruction": '¿Qué sabes del proyecto "Orion"?'}))
    assert project["status"] == "COMPLETED", project["response"]
    assert "Orion" in project["response"]
