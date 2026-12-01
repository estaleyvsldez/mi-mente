"""Process Manager: procesos de larga duración (p. ej. la aplicación creada) bajo control.

* Arranca en el sandbox (límites de recursos, entorno sin secretos) con su salida en un archivo
  de registro propio. Los servidores **necesitan la red local** para que STANLEY compruebe que
  responden, así que no se aíslan de la red (se registra en ``isolation``).
* Consultar estado, últimas líneas del registro, comprobar salud por HTTP (solo ``127.0.0.1``),
  detener (terminar con gracia y, si no responde, matar el árbol de procesos).
* Al apagar el backend se detienen todos; al arrancar, los que figuraban en marcha se marcan
  como detenidos (no se dejan procesos huérfanos sin control).
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from sqlalchemy import select

from stanley.backend.db import Database
from stanley.backend.db.base import utcnow
from stanley.backend.db.models import ComputerProcess
from stanley.computer.errors import ActionError
from stanley.security import Limits, SandboxManager
from stanley.security.sandbox import SandboxedProcess

MAX_PROCESSES = 10
SERVER_LIMITS = Limits(timeout_s=0, memory_mb=1024, cpu_s=24 * 3600, network=True)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


@dataclass
class _Live:
    handle: SandboxedProcess
    log: IO[bytes]
    port: int | None


class ProcessManager:
    def __init__(self, db: Database, sandbox: SandboxManager, logs_dir: Path) -> None:
        self.db = db
        self.sandbox = sandbox
        self.logs_dir = logs_dir
        self._live: dict[str, _Live] = {}
        self._lock = threading.RLock()

    def recover(self) -> int:
        """Procesos que figuraban en marcha de una ejecución anterior: ya no están bajo control."""
        with self.db.transaction() as session:
            rows = session.scalars(
                select(ComputerProcess).where(ComputerProcess.status == "running")
            ).all()
            for row in rows:
                row.status, row.ended_at = "stopped", utcnow()
            return len(rows)

    def start(
        self,
        name: str,
        argv: list[str],
        cwd: Path,
        *,
        actor: str,
        task_id: str | None = None,
        port: int | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._reap()
            if len(self._live) >= MAX_PROCESSES:
                raise ActionError(f"Límite de {MAX_PROCESSES} procesos gestionados alcanzado")
            if port is not None and port_in_use(port):
                raise ActionError(f"El puerto {port} ya está en uso", kind="port_in_use")
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            with self.db.transaction() as session:
                row = ComputerProcess(
                    task_id=task_id,
                    name=name[:100],
                    argv=argv,
                    cwd=str(cwd),
                    port=port,
                    status="starting",
                    log_path="",
                    started_by=actor,
                )
                session.add(row)
                session.flush()
                process_id = row.id
            log_path = self.logs_dir / f"{process_id}.log"
            log = log_path.open("ab")
            try:
                handle = self.sandbox.start(argv, cwd, log, limits=SERVER_LIMITS)
            except OSError as exc:
                log.close()
                self._finish(process_id, "failed", None)
                raise ActionError(f"No se pudo arrancar: {exc}") from exc
            self._live[process_id] = _Live(handle, log, port)
            with self.db.transaction() as session:
                stored = session.get(ComputerProcess, process_id)
                if stored is not None:
                    stored.pid, stored.status, stored.log_path = (
                        handle.proc.pid,
                        "running",
                        str(log_path),
                    )
        return self.get(process_id)

    def _finish(self, process_id: str, status: str, code: int | None) -> None:
        with self.db.transaction() as session:
            row = session.get(ComputerProcess, process_id)
            if row is not None and row.status in {"starting", "running"}:
                row.status, row.exit_code, row.ended_at = status, code, utcnow()

    def _reap(self) -> None:
        for process_id, live in list(self._live.items()):
            code = live.handle.proc.poll()
            if code is not None:
                self._close_live(process_id, live)
                self._finish(process_id, "exited", code)

    def _close_live(self, process_id: str, live: _Live) -> None:
        with contextlib.suppress(OSError):
            live.log.close()
        live.handle.cleanup()
        self._live.pop(process_id, None)

    def stop(self, process_id: str, *, grace_s: float = 3.0) -> dict[str, Any]:
        with self._lock:
            live = self._live.get(process_id)
            if live is None:
                self._reap()
                return self.get(process_id)
            proc = live.handle.proc
            if proc.poll() is None:
                self._terminate(live, grace_s)
            code = proc.poll()
            self._close_live(process_id, live)
            self._finish(process_id, "stopped", code)
        return self.get(process_id)

    @staticmethod
    def _terminate(live: _Live, grace_s: float) -> None:
        proc = live.handle.proc
        if sys.platform != "win32":
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGTERM)
        else:
            with contextlib.suppress(OSError):
                proc.terminate()
        deadline = time.monotonic() + grace_s
        while proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if proc.poll() is None:
            live.handle.kill()
        with contextlib.suppress(Exception):
            proc.wait(timeout=5)

    def close(self) -> None:
        with self._lock:
            for process_id in list(self._live):
                self.stop(process_id, grace_s=1.0)

    def get(self, process_id: str) -> dict[str, Any]:
        with self._lock:
            self._reap()
        with self.db.transaction() as session:
            row = session.get(ComputerProcess, process_id)
            if row is None:
                raise ActionError(f"No existe el proceso {process_id}", kind="not_found")
            return _view(row)

    def list(self, *, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            self._reap()
        with self.db.transaction() as session:
            rows = session.scalars(
                select(ComputerProcess).order_by(ComputerProcess.started_at.desc()).limit(limit)
            ).all()
            return [_view(r) for r in rows]

    def running_count(self) -> int:
        with self._lock:
            self._reap()
            return len(self._live)

    def logs(self, process_id: str, *, tail: int = 200, redact: Any = None) -> str:
        path = Path(self.get(process_id)["log_path"] or "")
        if not path.is_file():
            return ""
        lines = path.read_text("utf-8", "replace").splitlines()[-tail:]
        text = "\n".join(lines)
        return str(redact(text)) if redact else text

    def port_of(self, process_id: str) -> int:
        port = self.get(process_id).get("port")
        if not port:
            raise ActionError("El proceso no tiene puerto asignado")
        return int(port)

    def managed_port(self, port: int) -> bool:
        with self._lock:
            return any(live.port == port for live in self._live.values())

    def http(
        self, port: int, method: str, path: str, body: Any = None, *, timeout: float = 5.0
    ) -> dict[str, Any]:
        """Petición HTTP a un proceso gestionado (solo 127.0.0.1 y solo puertos gestionados)."""
        if not self.managed_port(port):
            raise ActionError(
                f"El puerto {port} no pertenece a un proceso gestionado", kind="denied"
            )
        if not path.startswith("/") or "//" in path or ".." in path:
            raise ActionError("Ruta HTTP no válida", kind="denied")
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(  # siempre http://127.0.0.1
            f"http://127.0.0.1:{port}{path}", data=data, method=method
        )
        request.add_header("Content-Type", "application/json")
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
                raw = response.read(1_000_000)
                status = response.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read(1_000_000), exc.code
        except (urllib.error.URLError, OSError) as exc:
            raise ActionError(
                f"Sin respuesta en el puerto {port}: {exc}", kind="transient"
            ) from exc
        text = raw.decode("utf-8", "replace")
        try:
            payload: Any = json.loads(text) if text else None
        except json.JSONDecodeError:
            payload = text[:2000]
        return {
            "status": status,
            "body": payload,
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 1),
        }

    def wait_healthy(self, port: int, path: str, *, timeout: float = 20.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        last: ActionError | None = None
        while time.monotonic() < deadline:
            try:
                result = self.http(port, "GET", path, timeout=2.0)
                if 200 <= result["status"] < 300:
                    return result
                last = ActionError(f"Estado HTTP {result['status']}", kind="transient")
            except ActionError as exc:
                if exc.kind == "denied":
                    raise
                last = exc
            time.sleep(0.25)
        raise ActionError(f"La aplicación no respondió a tiempo: {last}", kind="timeout")


def _view(row: ComputerProcess) -> dict[str, Any]:
    return {
        "id": row.id,
        "task_id": row.task_id,
        "name": row.name,
        "argv": row.argv,
        "cwd": row.cwd,
        "pid": row.pid,
        "port": row.port,
        "status": row.status,
        "exit_code": row.exit_code,
        "log_path": row.log_path,
        "started_by": row.started_by,
        "started_at": row.started_at.isoformat(),
        "ended_at": row.ended_at.isoformat() if row.ended_at else None,
        "url": f"http://127.0.0.1:{row.port}" if row.port and row.status == "running" else None,
    }
