from __future__ import annotations

import socket
from pathlib import Path

from fastapi.testclient import TestClient

from tests.backend.conftest import API, data

C = f"{API}/cyber"
ACK = "Declaro que el equipo local y sus carpetas son míos."


def _authorize(client: TestClient, targets: list[str], operations: list[str]) -> str:
    response = client.post(
        f"{C}/authorizations",
        json={
            "title": "Equipo propio",
            "basis": "own_asset",
            "authorized_by": "Stanley",
            "targets": targets,
            "operations": operations,
            "days": 1,
            "acknowledgement": ACK,
        },
    )
    assert response.status_code == 201, response.text
    return str(data(response)["id"])


def test_cyber_module_registered_and_status(client: TestClient) -> None:
    modules = {m["name"]: m["status"] for m in data(client.get(f"{API}/modules"))}
    assert modules["cyber"] == "available"
    status = data(client.get(f"{C}/status"))
    assert status["module"] == "STANLEY CYBER"
    assert status["posture"]["risk_level"] == "none"
    checks = {c["id"] for c in data(client.get(f"{C}/checks"))}
    assert checks == {
        "exposed_services",
        "file_permissions",
        "log_analysis",
        "ssh_config_review",
        "stanley_config_review",
        "web_headers",
        "tcp_ports",
    }


def test_authorization_validation_errors(client: TestClient) -> None:
    short = client.post(
        f"{C}/authorizations",
        json={
            "title": "x" * 5,
            "basis": "own_asset",
            "authorized_by": "S",
            "targets": ["local"],
            "operations": ["passive_local"],
            "acknowledgement": "corto",
        },
    )
    assert short.status_code == 422
    public = client.post(
        f"{C}/authorizations",
        json={
            "title": "Ajeno",
            "basis": "own_asset",
            "authorized_by": "S",
            "targets": ["host:1.1.1.1"],
            "operations": ["active"],
            "acknowledgement": ACK,
        },
    )
    assert public.status_code == 403
    assert "públicos" in public.json()["error"]["message"]


def test_passive_run_report_and_finding_update(client: TestClient, tmp_path: Path) -> None:
    config = tmp_path / "sshd_config"
    config.write_text("PermitRootLogin yes\nPasswordAuthentication yes\n", encoding="utf-8")
    auth_id = _authorize(client, [f"path:{config}"], ["passive_local"])
    response = client.post(
        f"{C}/runs",
        json={
            "check_id": "ssh_config_review",
            "target": f"path:{config}",
            "authorization_id": auth_id,
        },
    )
    assert response.status_code == 201
    run = data(response)
    assert run["status"] == "completed"
    assert run["explanation"].startswith("Ejecuté")
    findings = data(client.get(f"{C}/findings"))
    assert [f["severity"] for f in findings] == ["high", "medium"]  # priorizados
    updated = client.patch(f"{C}/findings/{findings[0]['id']}", json={"status": "fixed"})
    assert data(updated)["status"] == "fixed"
    markdown = client.get(f"{C}/report", params={"run_id": run["id"], "format": "markdown"})
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert "PermitRootLogin" not in markdown.text or "root" in markdown.text
    assert data(client.get(f"{C}/runs/{run['id']}"))["id"] == run["id"]


def test_denied_run_is_403_and_recorded(client: TestClient) -> None:
    auth_id = _authorize(client, ["local"], ["passive_local"])
    response = client.post(
        f"{C}/runs",
        json={"check_id": "tcp_ports", "target": "host:127.0.0.1", "authorization_id": auth_id},
    )
    assert response.status_code == 403
    run_id = response.json()["error"]["details"]["run_id"]
    assert data(client.get(f"{C}/runs/{run_id}"))["status"] == "denied"


def test_active_run_confirmation_flow(client: TestClient) -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    try:
        auth_id = _authorize(client, ["host:127.0.0.1"], ["active"])
        body = {
            "check_id": "tcp_ports",
            "target": "host:127.0.0.1",
            "authorization_id": auth_id,
            "params": {"ports": [port]},
            "actor": "ai",
        }
        pending = client.post(f"{C}/runs", json=body)
        assert pending.status_code == 202
        conf_id = data(pending)["confirmation"]["id"]
        refused = client.post(f"{C}/confirmations/{conf_id}", json={"approved_by": "ai"})
        assert refused.status_code == 403
        assert (
            client.post(f"{C}/confirmations/{conf_id}", json={"approved_by": "Stanley"}).status_code
            == 200
        )
        done = client.post(f"{C}/runs", json={**body, "confirmation_id": conf_id})
        assert done.status_code == 201
        assert data(done)["inventory"]["open"] == [port]
    finally:
        listener.close()


def test_knowledge_and_tools_endpoints(client: TestClient) -> None:
    cwe = data(client.get(f"{C}/kb/cwe/CWE-79"))
    assert cwe["source"]["url"] == "https://cwe.mitre.org/data/definitions/79.html"
    assert len(data(client.get(f"{C}/kb", params={"type": "attack"}))) == 10
    assert client.get(f"{C}/kb/cwe/CWE-0").status_code == 404
    tools = {t["id"]: t for t in data(client.get(f"{C}/tools"))}
    assert tools["nmap"]["integration"] == "pending"
