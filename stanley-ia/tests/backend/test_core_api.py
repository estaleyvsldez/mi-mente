from __future__ import annotations

import socket
from typing import Any

from fastapi.testclient import TestClient

from tests.backend.conftest import API, data

C = f"{API}/core"


def say(client: TestClient, text: str, **extra: Any) -> tuple[int, dict[str, Any]]:
    response = client.post(f"{C}/instructions", json={"instruction": text, **extra})
    return response.status_code, data(response)


def test_core_registered_with_real_capabilities(client: TestClient) -> None:
    modules = {m["name"]: m["status"] for m in data(client.get(f"{API}/modules"))}
    assert modules["core"] == "available"
    caps = data(client.get(f"{C}/capabilities"))
    tools = {t["id"]: t for t in caps["tools"]}
    assert {"system.health", "projects.create", "tasks.create", "cyber.run_check"} <= set(tools)
    assert not [t for t in tools if "exec" in t or "delete" in t]  # sin ejecución arbitraria
    assert tools["projects.create"]["permission"] == "N1"
    assert tools["projects.create"]["verifies_evidence"] is True
    # Bloque 8: el Model Router está conectado, pero sin modelos utilizables no ofrece capacidades
    assert caps["model_providers"] == [{"name": "model_router", "capabilities": []}]
    available = {m["name"] for m in caps["modules"] if m["status"] == "available"}
    assert available == {
        "core",
        "cyber",
        "model_router",
        "memory",
        "mission_engine",
        "computer",
        "dev",
        "quant",
        "media",
    }
    assert tools["dev.request"]["permission"] == "N1"  # Bloque 13


def test_instruction_to_plan_execution_and_evaluation(client: TestClient) -> None:
    code, mission = say(
        client, 'Crea un proyecto llamado "Delta" y añade la tarea "Primera" al proyecto "Delta"'
    )
    assert code == 201
    assert mission["status"] == "COMPLETED"
    assert [s["tool"] for s in mission["plan"]] == ["projects.create", "tasks.create"]
    assert all(c["verified"] for c in mission["evaluation"]["criteria"])
    projects = data(client.get(f"{API}/projects"))
    assert [p["slug"] for p in projects] == ["delta"]  # existe de verdad en la BD
    tasks = data(client.get(f"{API}/projects/{projects[0]['id']}/tasks"))
    assert [t["title"] for t in tasks] == ["Primera"]
    activity = data(client.get(f"{API}/activity", params={"entity_type": "project"}))
    assert activity[0]["actor"] == "core:user"
    again = data(client.get(f"{C}/missions/{mission['id']}"))
    assert again["evaluation"]["success"] is True
    assert any(m["id"] == mission["id"] for m in data(client.get(f"{C}/missions")))


def test_duplicate_project_fails_honestly(client: TestClient) -> None:
    say(client, 'Crea un proyecto llamado "Eco"')
    _, mission = say(client, 'Crea un proyecto llamado "Eco"')
    assert mission["status"] == "FAILED"
    assert "Ya existe" in mission["plan"][0]["error"]


def test_unsupported_sensitive_and_unclear(client: TestClient) -> None:
    # Publicar es una acción sensible: CORE pide aclaración y no ejecuta nada
    assert say(client, "Sube un vídeo a TikTok")[1]["status"] in {"FAILED", "NEEDS_CLARIFICATION"}
    # Bloque 15: MEDIA responde con su estado real (sin producir ni publicar nada)
    _, script = say(client, "Escribe un guion para YouTube")
    assert [s["tool"] for s in script["plan"]] == ["media.request"]
    assert "no tiene proyectos" in script["response"]
    assert say(client, "Borra todos los proyectos")[1]["outcome"] == "sensitive"
    assert say(client, "Compra bitcoin")[1]["status"] == "NEEDS_CLARIFICATION"
    assert say(client, "Entrena un modelo propio")[1]["outcome"] == "unsupported"
    # Bloque 14: QUANT responde con su estado real (sin datos no ejecuta ni inventa nada)
    _, quant = say(client, "Haz un backtest de trading")
    assert [s["tool"] for s in quant["plan"]] == ["quant.request"]
    assert "no tiene datos" in quant["response"]
    assert data(client.get(f"{API}/projects")) == []  # nada se ejecutó


def test_cyber_through_core_requires_authorization_and_human_approval(
    client: TestClient,
) -> None:
    _, missing = say(client, "Revisa la configuración de STANLEY")
    assert "CORE no crea autorizaciones" in missing["plan"][0]["error"]
    client.post(
        f"{API}/cyber/authorizations",
        json={
            "title": "Equipo propio",
            "basis": "own_asset",
            "authorized_by": "Stanley",
            "targets": ["local", "host:127.0.0.1"],
            "operations": ["passive_local", "active"],
            "days": 1,
            "acknowledgement": "Este equipo es mío; autorizo la auditoría.",
        },
    )
    _, passive = say(client, "Revisa la configuración de STANLEY")
    assert passive["status"] == "COMPLETED"
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    try:
        code, active = say(client, f"Escanea el puerto {port} del host 127.0.0.1", actor="ai")
        assert code == 202
        assert active["status"] == "WAITING_APPROVAL"
        step = next(s for s in active["plan"] if s["status"] == "WAITING_APPROVAL")
        url = f"{C}/missions/{active['id']}/steps/{step['id']}/approve"
        assert client.post(url, json={"approved_by": "ai"}).status_code == 403
        done = client.post(url, json={"approved_by": "Stanley"})
        assert done.status_code == 200
        final = data(done)
        assert final["status"] == "COMPLETED"
        assert f"puertos abiertos: [{port}]" in final["response"]
    finally:
        listener.close()


def test_cancel_and_errors(client: TestClient) -> None:
    code, mission = say(client, "Muestra los proyectos", auto_run=False)
    assert code == 202
    assert mission["status"] == "PENDING"
    cancelled = data(client.post(f"{C}/missions/{mission['id']}/cancel", json={"actor": "S"}))
    assert cancelled["status"] == "CANCELLED"
    assert client.get(f"{C}/missions/msn_x").status_code == 404
    approve = client.post(
        f"{C}/missions/{mission['id']}/steps/s1/approve", json={"approved_by": "S"}
    )
    assert approve.status_code == 409
    assert client.post(f"{C}/instructions", json={"instruction": ""}).status_code == 422
