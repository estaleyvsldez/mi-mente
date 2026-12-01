"""API /api/v1/missions y /agents, interfaz /misiones, CORE y reinicio de la aplicación real."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

import tests.missions.extension  # noqa: F401 - plantillas de prueba (esperas reales)
from stanley.backend.api import create_app
from tests.backend.conftest import API, MakeSettings, authenticate, data

M = f"{API}/missions"
HUMAN = {"X-Stanley-Actor": "Stanley"}


def wait_for(
    client: TestClient, mission_id: str, states: set[str], timeout: float = 30
) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        mission = data(client.get(f"{M}/{mission_id}"))
        if mission["status"] in states and not mission["running"]:
            return dict(mission)
        time.sleep(0.1)
    raise AssertionError(f"La misión no llegó a {states}: {mission['status']}")


def project(tmp_path: Path) -> Path:
    root = tmp_path / "proyecto"
    (root / "tests").mkdir(parents=True)
    (root / "app.py").write_text("def suma(a, b):\n    return a + b\n", encoding="utf-8")
    (root / "tests" / "test_app.py").write_text(
        "import pathlib, sys\nsys.path.insert(0, str(pathlib.Path(__file__).parents[1]))\n"
        "from app import suma\n\ndef test_suma():\n    assert suma(1, 1) == 2\n",
        encoding="utf-8",
    )
    return root


def test_api_mission_lifecycle_with_approval(client: TestClient, tmp_path: Path) -> None:
    root = project(tmp_path)
    body = {
        "objective": "Revisa el código del proyecto y su seguridad",
        "inputs": {"paths": [str(root)]},
    }
    plan = data(client.post(f"{M}/plan", json=body))
    assert plan["template"] == "code_audit"
    assert len(plan["tasks"]) == 8
    created = client.post(M, json=body, headers=HUMAN)
    assert created.status_code == 201
    mission_id = data(created)["id"]
    waiting = wait_for(client, mission_id, {"WAITING_APPROVAL"})
    approvals = data(client.get(f"{M}/approvals"))
    assert len(approvals) == 1
    denied = client.post(
        f"{M}/approvals/{approvals[0]['id']}/approve", json={}, headers={"X-Stanley-Actor": "ai"}
    )
    assert denied.status_code == 403
    ok = client.post(f"{M}/approvals/{approvals[0]['id']}/approve", json={}, headers=HUMAN)
    assert ok.status_code == 200
    done = wait_for(client, mission_id, {"COMPLETED", "PARTIAL"})
    assert done["status"] == "COMPLETED", done["error"]
    tests_task = next(t for t in done["tasks"] if t["action"] == "tests.run")
    assert "1 passed" in tests_task["output"]
    assert waiting["progress"]["total"] == 8
    report = client.get(f"{M}/{mission_id}/report")
    assert report.status_code == 200
    assert "Revisión independiente: Aprobado" in report.text
    history = data(client.get(f"{M}/{mission_id}/history"))
    assert {"planned", "approval_requested", "approved", "finished"} <= {h["kind"] for h in history}
    assert data(client.get(f"{M}/{mission_id}/runs"))
    monitor = data(client.get(f"{M}/monitor"))
    assert monitor["missions"]["by_status"]["COMPLETED"] == 1
    assert data(client.get(M))[0]["id"] == mission_id


def test_api_controls_errors_and_agents(client: TestClient) -> None:
    created = data(
        client.post(
            M,
            json={
                "objective": "prueba secuencial",
                "inputs": {"text": "s=0.4;n=3"},
                "review": "never",
            },
            headers=HUMAN,
        )
    )
    mission_id = created["id"]
    assert client.post(f"{M}/{mission_id}/pause", headers=HUMAN).status_code == 200
    paused = wait_for(client, mission_id, {"PAUSED"})
    assert paused["status"] == "PAUSED"
    assert client.post(f"{M}/{mission_id}/pause", headers=HUMAN).status_code == 409
    assert client.post(f"{M}/{mission_id}/resume", headers=HUMAN).status_code == 200
    assert wait_for(client, mission_id, {"COMPLETED"})["status"] == "COMPLETED"
    assert client.post(f"{M}/{mission_id}/cancel", headers=HUMAN).status_code == 409
    assert client.get(f"{M}/no-existe").status_code == 404
    assert client.post(M, json={"objective": "x"}).status_code == 422
    bad_path = client.post(
        M, json={"objective": "revisa el código", "inputs": {"paths": ["/no/existe"]}}
    )
    assert bad_path.status_code == 422
    agents = data(client.get(f"{API}/agents"))
    ids = {a["id"] for a in agents}
    assert {"research", "programming", "trading", "media", "security", "review"} <= ids
    research = data(client.get(f"{API}/agents/research"))
    assert research["model_available"] is False  # sin proveedores conectados
    patched = client.patch(f"{API}/agents/media", json={"enabled": False})
    assert data(patched)["status"] == "disabled"
    assert client.get(f"{API}/agents/nadie").status_code == 404


def test_missions_ui_is_served(client: TestClient) -> None:
    page = client.get("/misiones")
    assert page.status_code == 200
    assert "STANLEY · Misiones" in page.text
    js = client.get("/ui/misiones.js")
    assert js.status_code == 200
    assert "innerHTML" not in js.text
    assert client.get("/ui/misiones.css").status_code == 200
    assert 'href="/misiones"' in client.get("/memoria").text


def test_core_delegates_missions(client: TestClient, tmp_path: Path) -> None:
    root = project(tmp_path)
    said = data(
        client.post(
            f"{API}/core/instructions",
            json={"instruction": f"Crea una misión para revisar el código del proyecto {root}"},
        )
    )
    assert said["status"] == "COMPLETED", said["response"]
    step = said["plan"][0]
    assert step["tool"] == "missions.create"
    mission_id = step["result"]["data"]["mission_id"]
    mission = data(client.get(f"{M}/{mission_id}"))
    assert mission["source"] == "contract"
    assert mission["inputs"]["paths"] == [str(root)]


def test_10_application_restart_recovers_mission(make_settings: MakeSettings) -> None:
    settings = make_settings()
    with TestClient(create_app(settings)) as client:
        authenticate(client)
        mission_id = data(
            client.post(
                M,
                json={
                    "objective": "prueba secuencial",
                    "inputs": {"text": "s=0.5;n=3"},
                    "review": "never",
                },
                headers=HUMAN,
            )
        )["id"]
        time.sleep(0.7)
    with TestClient(create_app(settings)) as client:  # STANLEY arranca de nuevo
        authenticate(client)
        recovered = data(client.get(f"{M}/{mission_id}"))
        assert recovered["status"] == "PAUSED"
        assert recovered["tasks"][0]["status"] == "COMPLETED"
        assert client.post(f"{M}/{mission_id}/resume", headers=HUMAN).status_code == 200
        assert wait_for(client, mission_id, {"COMPLETED"})["status"] == "COMPLETED"
