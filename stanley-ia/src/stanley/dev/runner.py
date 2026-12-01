"""ComputerRunner: el único camino de STANLEY DEV hacia el ordenador.

Cada archivo que se escribe, cada comando, prueba o servidor se ejecuta como una **tarea del
COMPUTER ENGINE** (Bloque 11). Por tanto hereda, sin duplicarlos:

* la política de comandos (sin shell, lista de programas, niveles 1-3);
* el sandbox (límites, sin secretos en el entorno, red aislada si el sistema lo permite);
* las autorizaciones humanas (nivel 2/3) y el registro de actividad;
* la auditoría del SECURITY ENGINE (``ToolGuard``).

Si una acción necesita autorización, se devuelve ``needs_approval`` con la tarea pendiente: DEV
se detiene y no sigue hasta que una persona decida.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stanley.computer import ComputerEngine, StepSpec, TaskCreate

MAX_STEPS = 50


class NeedsApproval(Exception):  # se detiene a la espera de una persona (no es un fallo)
    def __init__(self, task_id: str, approvals: list[dict[str, Any]]) -> None:
        super().__init__(f"La tarea {task_id} espera autorización")
        self.task_id = task_id
        self.approvals = approvals


@dataclass
class CommandResult:
    command: list[str]
    exit_code: int | None
    output: str
    duration_s: float
    task_id: str
    status: str
    isolation: dict[str, Any] = field(default_factory=dict)
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "completed" and self.exit_code == 0


class ComputerRunner:
    def __init__(self, computer: ComputerEngine, actor: str) -> None:
        self.computer = computer
        self.actor = actor

    def _run(
        self, objective: str, steps: list[StepSpec], workdir: Path, timeout_s: float
    ) -> dict[str, Any]:
        task = self.computer.run_and_wait(
            TaskCreate(
                objective=objective[:2000],
                steps=steps,
                workdir=str(workdir),
                timeout_s=max(5.0, min(timeout_s, 7200)),
            ),
            actor=self.actor,
            timeout=timeout_s + 30,
        )
        if task["status"] == "waiting_approval":
            raise NeedsApproval(task["id"], task["approvals"])
        return task

    def write_files(self, root: Path, files: dict[str, str], *, reason: str) -> list[str]:
        """Escribe (crea o sobrescribe) archivos del proyecto, en lotes de tareas."""
        written: list[str] = []
        items = sorted(files.items())
        for start in range(0, len(items), MAX_STEPS):
            batch = items[start : start + MAX_STEPS]
            steps = [
                StepSpec(
                    title=f"Escribir {rel}",
                    action="files.write",
                    params={"path": rel, "content": content, "overwrite": True},
                )
                for rel, content in batch
            ]
            task = self._run(f"STANLEY DEV: {reason}", steps, root, 300)
            if task["status"] != "completed":
                errors = "; ".join(e["message"][:200] for e in task["errors"])
                raise RuntimeError(f"No se pudieron escribir los archivos: {errors}")
            written += [rel for rel, _ in batch]
        return written

    def mkdir(self, path: Path) -> None:
        parent = path.parent
        self.computer.files.resolve(str(parent))  # dentro de las raíces autorizadas
        task = self._run(
            f"STANLEY DEV: crear {path.name}",
            [
                StepSpec(
                    title=f"Crear {path.name}", action="files.mkdir", params={"path": path.name}
                )
            ],
            parent,
            60,
        )
        if task["status"] != "completed":
            raise RuntimeError(task["result"].get("summary", "No se pudo crear la carpeta"))

    def run(
        self,
        root: Path,
        command: list[str],
        *,
        title: str,
        timeout_s: float = 300,
        network: bool = False,
        keep_output: int = 200_000,
    ) -> CommandResult:
        step = StepSpec(
            title=title,
            action="terminal.run",
            params={
                "command": command,
                "timeout_s": timeout_s,
                "network": network,
                "expect_exit": None,
                "keep_output": keep_output,
            },
        )
        task = self._run(f"STANLEY DEV: {title}", [step], root, timeout_s + 10)
        info = task["steps"][0]
        result = info.get("result") or {}
        return CommandResult(
            command=command,
            exit_code=result.get("exit_code"),
            # Windows escribe «\r\n»: se normaliza para que los analizadores (``^…$``) funcionen
            output=str(result.get("output", "")).replace("\r\n", "\n"),
            duration_s=float(result.get("duration_s") or 0),
            task_id=task["id"],
            status=task["status"],
            isolation=result.get("isolation") or {},
            error=info.get("error", ""),
        )

    def start_server(
        self, root: Path, command: list[str], *, name: str, health_path: str
    ) -> dict[str, Any]:
        step = StepSpec(
            title=f"Arrancar {name}",
            action="process.start",
            retries=2,
            params={"name": name, "command": command, "port": "auto", "health_path": health_path},
        )
        task = self._run(f"STANLEY DEV: arrancar {name}", [step], root, 120)
        if task["status"] != "completed":
            errors = "; ".join(e["message"][:400] for e in task["errors"])
            raise RuntimeError(f"La aplicación no arrancó: {errors}")
        return dict(task["context"])

    def stop_server(self, root: Path, process_id: str) -> bool:
        step = StepSpec(
            title="Detener la aplicación", action="process.stop", params={"process_id": process_id}
        )
        task = self._run("STANLEY DEV: detener la aplicación", [step], root, 60)
        return bool(task["status"] == "completed")

    def http(
        self, root: Path, port: int, method: str, path: str, body: Any = None
    ) -> dict[str, Any]:
        step = StepSpec(
            title=f"{method} {path}",
            action="http.request",
            params={"port": port, "method": method, "path": path, "json_body": body},
        )
        task = self._run(f"STANLEY DEV: comprobar {path}", [step], root, 60)
        info = task["steps"][0]
        if task["status"] != "completed":
            return {"status": None, "error": info.get("error", "")}
        return dict(info.get("result") or {})


def git_identity() -> list[str]:
    """``git`` con identidad propia y sin ganchos del repositorio (permitido por la política)."""
    hooks = "NUL" if os.name == "nt" else "/dev/null"
    return [
        "git",
        "-c",
        "user.name=STANLEY DEV",
        "-c",
        "user.email=stanley-dev@localhost",
        "-c",
        f"core.hooksPath={hooks}",
        "-c",
        "commit.gpgsign=false",
    ]
