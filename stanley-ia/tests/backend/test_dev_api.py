"""API de STANLEY DEV (``/api/v1/dev``, Bloque 13): sesión, permisos, CORE e interfaz."""

from __future__ import annotations

import time
from typing import Any

from fastapi.testclient import TestClient

from tests.backend.conftest import API, data
from tests.backend.test_security_engine import login, make_user

D = f"{API}/dev"
UBER = "Quiero una aplicación parecida a Uber para pedir viajes con conductores"
VIEWER_PASSWORD = "clave-de-vera-1234"  # noqa: S105  # pragma: allowlist secret
MEMBER_PASSWORD = "clave-de-mario-1234"  # noqa: S105  # pragma: allowlist secret


def wait_idle(client: TestClient, dev_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        project = data(client.get(f"{D}/projects/{dev_id}"))
        if not project["running"] and project["status"] not in {"running", "planning", "pending"}:
            return dict(project)
        time.sleep(0.2)
    raise AssertionError(f"El proyecto no se detuvo: {project}")


def test_dev_module_is_available_with_honest_capabilities(client: TestClient) -> None:
    modules = {m["name"]: m["status"] for m in data(client.get(f"{API}/modules"))}
    assert modules["dev"] == "available"
    caps = data(client.get(f"{D}/capabilities"))
    assert [k["id"] for k in caps["kinds"] if k["generator"]] == ["web_app"]
    # Sin proveedores de modelos: cada rol se declara no disponible (no se inventa)
    assert not any(m["available"] for m in caps["models"].values())
    assert caps["memory"] is True


def test_create_analyze_and_wait_for_design_review(client: TestClient) -> None:
    created = client.post(f"{D}/projects", json={"idea": UBER})
    assert created.status_code == 201, created.text
    project = wait_idle(client, data(created)["id"])
    assert (project["status"], project["blocked_reason"]) == ("blocked", "design_review")
    detail = data(client.get(f"{D}/projects/{project['id']}"))
    assert detail["spec"]["archetype"] == "ride_hailing"
    assert detail["design"]["stack"]["chosen"] == "python-stdlib"
    assert data(client.get(f"{D}/projects/{project['id']}/tasks"))  # el plan ya existe
    assert data(client.get(f"{D}/projects/{project['id']}/files")) == []  # nada escrito aún
    # Mientras espera una decisión, «run» no avanza
    assert client.post(f"{D}/projects/{project['id']}/run").status_code == 409
    listed = data(client.get(f"{D}/projects"))
    assert [p["id"] for p in listed] == [project["id"]]


def test_validation_and_unknown_project(client: TestClient) -> None:
    assert client.post(f"{D}/projects", json={"idea": "corta"}).status_code == 422
    assert client.get(f"{D}/projects/no-existe").status_code == 404
    bad = client.post(f"{D}/projects/x/approve", json={"decision": "todo"})
    assert bad.status_code == 422
    path = client.post(f"{D}/projects/import", json={"path": "/etc"})
    assert path.status_code == 403


def test_permissions_by_role(client: TestClient) -> None:
    created = data(client.post(f"{D}/projects", json={"idea": UBER, "start": False}))
    make_user(client, "vera", "viewer", VIEWER_PASSWORD)
    viewer = login(client, "vera", VIEWER_PASSWORD)
    assert client.get(f"{D}/projects", headers=viewer).status_code == 200
    for method, path, body in (
        ("POST", "/projects", {"idea": UBER}),
        ("POST", f"/projects/{created['id']}/run", None),
        ("POST", f"/projects/{created['id']}/terminal", {"command": ["python", "--version"]}),
        ("POST", f"/projects/{created['id']}/approve", {"decision": "design"}),
        ("PUT", f"/projects/{created['id']}/file", {"path": "a.py", "content": "x = 1\n"}),
    ):
        response = client.request(method, f"{D}{path}", json=body, headers=viewer)
        assert response.status_code == 403, (path, response.text)
    # Otra persona con permiso de ejecutar no puede dirigir un proyecto ajeno
    make_user(client, "mario", "member", MEMBER_PASSWORD)
    member = login(client, "mario", MEMBER_PASSWORD)
    other = client.post(f"{D}/projects/{created['id']}/run", headers=member)
    assert other.status_code == 403
    assert "otra persona" in other.json()["error"]["message"]


def test_ai_declared_actor_cannot_create(client: TestClient) -> None:
    response = client.post(
        f"{D}/projects", json={"idea": UBER}, headers={"X-Stanley-Actor": "ai:modelo"}
    )
    assert response.status_code == 403


def test_core_instruction_creates_a_dev_project(client: TestClient) -> None:
    response = client.post(
        f"{API}/core/instructions",
        json={
            "instruction": "Crea una aplicación para gestionar las reservas de un gimnasio",
            "wait": True,
        },
    )
    assert response.status_code == 201, response.text
    mission = data(response)
    assert [step["tool"] for step in mission["plan"]] == ["dev.request"]
    assert mission["status"] == "COMPLETED"
    projects = data(client.get(f"{D}/projects"))
    assert len(projects) == 1
    project = wait_idle(client, projects[0]["id"])
    assert project["blocked_reason"] == "design_review"  # CORE no aprueba por la persona


def test_desarrollo_page_is_served_and_linked(client: TestClient) -> None:
    page = client.get("/desarrollo")
    assert page.status_code == 200
    assert "/ui/desarrollo.js" in page.text
    assert "/ui/sesion.js" in page.text
    assert client.get("/ui/desarrollo.js").status_code == 200
    assert client.get("/ui/desarrollo.css").status_code == 200
    for other in ("/ordenador", "/misiones", "/memoria", "/seguridad"):
        assert 'href="/desarrollo"' in client.get(other).text
