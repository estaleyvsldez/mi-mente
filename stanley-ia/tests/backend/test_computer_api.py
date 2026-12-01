"""API del Computer Engine (``/api/v1/computer``) y página ``/ordenador``."""

from __future__ import annotations

import time
from typing import Any

from fastapi.testclient import TestClient

from tests.backend.conftest import API, data

C = f"{API}/computer"


def wait(client: TestClient, task_id: str, timeout: float = 60) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        task = data(client.get(f"{C}/tasks/{task_id}"))
        if not task["running"] and task["status"] != "pending":
            return dict(task)
        assert time.monotonic() < deadline, task
        time.sleep(0.05)


def create(client: TestClient, objective: str, **extra: Any) -> dict[str, Any]:
    response = client.post(f"{C}/tasks", json={"objective": objective, **extra})
    assert response.status_code == 201, response.text
    return wait(client, data(response)["id"])


def test_status_reports_real_capabilities(client: TestClient) -> None:
    status = data(client.get(f"{C}/status"))
    assert status["sandbox"]["filesystem_isolation"] is False
    assert "files.write" in status["actions"]
    assert {a["id"] for a in status["applications"]} == {
        "editor",
        "navegador",
        "archivos",
        "calculadora",
    }
    assert data(client.get(f"{C}/actions"))


def test_task_lifecycle_history_and_files(client: TestClient) -> None:
    task = create(client, 'Crea la carpeta "api-demo"')
    assert task["status"] == "completed"
    assert task["template"] == "carpeta"
    listed = data(client.get(f"{C}/tasks"))
    assert listed[0]["id"] == task["id"]
    history = data(client.get(f"{C}/history", params={"task_id": task["id"]}))
    assert history[0]["tool"] == "files.mkdir"
    files = data(client.get(f"{C}/files", params={"path": "."}))
    assert {"name": "api-demo", "type": "dir", "bytes": None} in files["entries"]


def test_dangerous_and_escaping_requests_are_refused(client: TestClient) -> None:
    steps = [{"title": "x", "action": "terminal.run", "params": {"command": "rm -rf /"}}]
    response = client.post(f"{C}/tasks", json={"objective": "Peligro", "steps": steps})
    assert response.status_code == 422
    assert "seguridad" in response.json()["error"]["message"]
    assert client.get(f"{C}/files", params={"path": "../.."}).status_code == 403
    check = data(client.post(f"{C}/commands/check", json={"command": "shutdown -h now"}))
    assert check["allowed"] is False
    check = data(client.post(f"{C}/commands/check", json={"command": "python -m pytest"}))
    assert check["allowed"] is True
    assert check["level"] == 1


def test_approval_flow_only_a_person_decides(client: TestClient) -> None:
    create(client, 'Crea la carpeta "borrar"')
    steps = [{"title": "Borrar", "action": "files.delete", "params": {"path": "borrar"}}]
    response = client.post(f"{C}/tasks", json={"objective": "Borrar", "steps": steps})
    task = wait(client, data(response)["id"])
    assert task["status"] == "waiting_approval"
    approvals = data(client.get(f"{C}/approvals"))
    assert approvals[0]["confirmation_required"] == "CONFIRMO files.delete"
    url = f"{C}/approvals/{approvals[0]['id']}/approve"
    denied = client.post(
        url, json={"confirmation": "CONFIRMO files.delete"}, headers={"X-Stanley-Actor": "ai"}
    )
    assert denied.status_code == 403
    assert client.post(url, json={"confirmation": "no"}).status_code == 409
    done = client.post(url, json={"confirmation": "CONFIRMO files.delete"})
    assert done.status_code == 200
    assert wait(client, task["id"])["status"] == "completed"


def test_cancel_and_unknown_task(client: TestClient) -> None:
    assert client.get(f"{C}/tasks/nope").status_code == 404
    steps = [{"title": "Borrar", "action": "files.delete", "params": {"path": "x"}}]
    create(client, 'Crea la carpeta "x"')
    response = client.post(f"{C}/tasks", json={"objective": "Borrar", "steps": steps})
    task_id = data(response)["id"]
    wait(client, task_id)
    cancelled = data(client.post(f"{C}/tasks/{task_id}/cancel"))
    assert cancelled["status"] == "cancelled"
    assert client.post(f"{C}/tasks/{task_id}/cancel").status_code == 409


def test_process_logs_and_stop(client: TestClient) -> None:
    script = (
        "import sys\nfrom http.server import HTTPServer, BaseHTTPRequestHandler\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        self.send_response(200); self.end_headers()\n"
        "print('arrancado', flush=True)\n"
        "HTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()\n"
    )
    steps = [
        {"title": "Script", "action": "files.write", "params": {"path": "s.py", "content": script}},
        {
            "title": "Arrancar",
            "action": "process.start",
            "params": {
                "name": "s",
                "command": ["python", "s.py", "{port}"],
                "port": "auto",
                "health_path": "/",
            },
        },
    ]
    response = client.post(f"{C}/tasks", json={"objective": "Servidor", "steps": steps})
    task = wait(client, data(response)["id"])
    assert task["status"] == "completed", task["errors"]
    process = data(client.get(f"{C}/processes"))[0]
    assert process["status"] == "running"
    logs = data(client.get(f"{C}/processes/{process['id']}/logs"))
    assert "arrancado" in logs["lines"]
    stopped = data(client.post(f"{C}/processes/{process['id']}/stop"))
    assert stopped["status"] == "stopped"


def test_page_is_served_and_linked_from_the_other_sections(client: TestClient) -> None:
    page = client.get("/ordenador")
    assert page.status_code == 200
    assert "/ui/ordenador.js" in page.text
    assert client.get("/ui/ordenador.js").status_code == 200
    assert client.get("/ui/ordenador.css").status_code == 200
    for other in ("/misiones", "/memoria"):
        assert 'href="/ordenador"' in client.get(other).text
