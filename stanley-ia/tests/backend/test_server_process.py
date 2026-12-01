"""Prueba de extremo a extremo con el servidor REAL (uvicorn) en un proceso aparte.

Arranca ``python -m stanley backend serve``, guarda datos por HTTP, detiene el proceso, lo vuelve
a arrancar y comprueba que los datos siguen ahí. Es la validación central del Bloque 5.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def running_server(env: dict[str, str], port: int) -> Iterator[httpx.Client]:
    command = [sys.executable, "-m", "stanley", "backend", "serve", "--port", str(port)]
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    process = subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=flags,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_until_healthy(base, process)
        with httpx.Client(base_url=base, timeout=10) as client:
            yield client
    finally:
        _stop(process)


def _wait_until_healthy(base: str, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output = process.stdout.read().decode(errors="replace") if process.stdout else ""
            pytest.fail(f"El servidor terminó al arrancar:\n{output}")
        try:
            if httpx.get(f"{base}/api/v1/health", timeout=1).status_code == 200:
                return
        except httpx.TransportError:
            time.sleep(0.2)
    pytest.fail("El servidor no respondió en 30 s")


def _stop(process: subprocess.Popen[bytes]) -> None:
    """Parada limpia (Ctrl+C / Ctrl+Break) para que se ejecute el apagado ordenado."""
    if process.poll() is None:
        process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
    if process.stdout:
        process.stdout.close()


def _data(response: httpx.Response, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json()["data"]


def _login(api: httpx.Client) -> str:
    """Bloque 12: propietario (solo la primera vez, desde 127.0.0.1) e inicio de sesión real."""
    owner = {
        "username": "user",
        "password": "propietario-de-pruebas-2026",  # pragma: allowlist secret
    }
    if not _data(api.get("/api/v1/auth/status"))["configured"]:
        _data(api.post("/api/v1/auth/bootstrap", json=owner), 201)
    token = str(_data(api.post("/api/v1/auth/login", json=owner))["token"])
    api.headers["X-Stanley-Session"] = token
    return token


def test_real_server_stores_and_recovers_data_after_restart(tmp_path: Path) -> None:
    port = _free_port()
    env = {
        **os.environ,
        "STANLEY_HOME": str(tmp_path / "home"),
        "STANLEY_DATABASE_URL": f"sqlite:///{(tmp_path / 'real.db').as_posix()}",
        "PYTHONPATH": str(PROJECT_ROOT / "src"),
    }

    with running_server(env, port) as api:
        assert _data(api.get("/api/v1/health"))["status"] == "ok"
        assert api.get("/api/v1/projects").status_code == 401  # sin sesión no hay datos
        token = _login(api)
        project = _data(
            api.post("/api/v1/projects", json={"slug": "real", "name": "Servidor real"}), 201
        )
        task = _data(
            api.post(f"/api/v1/projects/{project['id']}/tasks", json={"title": "Persistir"}), 201
        )
        run = _data(
            api.post(
                "/api/v1/runs",
                json={"kind": "demo", "triggered_by": "prueba", "task_id": task["id"]},
            ),
            201,
        )
        _data(api.put("/api/v1/settings/demo.valor", json={"value": {"n": 42}}), 201)

    assert (tmp_path / "real.db").is_file()

    with running_server(env, port) as api:  # segundo arranque: nuevo proceso
        api.headers["X-Stanley-Session"] = token  # la sesión sigue siendo válida tras reiniciar
        assert _data(api.get(f"/api/v1/projects/{project['id']}")) == project
        tasks = _data(api.get(f"/api/v1/projects/{project['id']}/tasks"))
        assert [t["id"] for t in tasks] == [task["id"]]
        assert _data(api.get(f"/api/v1/runs/{run['id']}"))["kind"] == "demo"
        assert _data(api.get("/api/v1/settings/demo.valor"))["value"] == {"n": 42}
        kinds = [e["kind"] for e in _data(api.get("/api/v1/system/events"))]
        assert kinds.count("startup") == 2
        if os.name != "nt":  # en POSIX la parada por SIGINT es siempre ordenada
            assert kinds == ["startup", "shutdown", "startup"]
