"""MediaRunner: el único camino de STANLEY MEDIA hacia ffmpeg y ffprobe.

Cada orden se ejecuta como una **tarea del COMPUTER ENGINE** (Bloque 11) con la carpeta del
proyecto como directorio de trabajo. Así hereda, sin duplicarlos:
- la política de comandos, con el validador de ffmpeg: solo rutas relativas, sin red, sin
  filtros que lean archivos;
- el sandbox: límites de tiempo, CPU, memoria y tamaño de archivo, sin secretos y sin red;
- el registro de actividad y la auditoría.

Las órdenes las construye el código como listas de argumentos: nunca texto de shell.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stanley.computer import ComputerEngine, StepSpec, TaskCreate


class MediaRunError(Exception):
    def __init__(self, message: str, result: RunResult | None = None) -> None:
        super().__init__(message)
        self.result = result


@dataclass
class RunResult:
    command: list[str]
    exit_code: int | None
    output: str
    duration_s: float
    task_id: str
    status: str
    error: str = ""
    isolation: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == "completed" and self.exit_code == 0

    def failure(self) -> str:
        lines = [ln for ln in self.output.strip().splitlines() if ln.strip()][-6:]
        return self.error or "\n".join(lines) or f"código {self.exit_code}"


class MediaRunner:
    def __init__(self, computer: ComputerEngine, actor: str) -> None:
        self.computer = computer
        self.actor = actor

    def run(
        self,
        argv: list[str],
        cwd: Path,
        *,
        title: str,
        timeout_s: float = 300,
        cpu_s: int | None = None,
        file_mb: int | None = None,
        memory_mb: int | None = None,
    ) -> RunResult:
        params: dict[str, Any] = {
            "command": argv,
            "timeout_s": timeout_s,
            "network": False,
            "expect_exit": None,
            "keep_output": 60_000,
        }
        if cpu_s:
            params["cpu_s"] = cpu_s
        if file_mb:
            params["file_mb"] = file_mb
        if memory_mb:
            params["memory_mb"] = memory_mb
        task = self.computer.run_and_wait(
            TaskCreate(
                objective=f"STANLEY MEDIA: {title}"[:2000],
                steps=[StepSpec(title=title[:200], action="terminal.run", params=params)],
                workdir=str(cwd),
                timeout_s=max(5.0, min(timeout_s + 10, 7200)),
            ),
            actor=self.actor,
            timeout=timeout_s + 60,
        )
        info = task["steps"][0]
        result = info.get("result") or {}
        return RunResult(
            command=argv,
            exit_code=result.get("exit_code"),
            output=str(result.get("output", "")).replace("\r\n", "\n"),
            duration_s=float(result.get("duration_s") or 0),
            task_id=task["id"],
            status=task["status"],
            error=str(info.get("error") or ""),
            isolation=result.get("isolation") or {},
        )

    def ffmpeg(
        self, args: list[str], cwd: Path, *, title: str, loglevel: str = "error", **limits: Any
    ) -> RunResult:
        """``loglevel="info"`` para filtros que informan por el registro (``silencedetect``)."""
        argv = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", loglevel, "-y", *args]
        result = self.run(argv, cwd, title=title, **limits)
        if not result.ok:
            raise MediaRunError(f"ffmpeg falló ({title}): {result.failure()}", result)
        return result

    def probe(self, rel_path: str, cwd: Path) -> dict[str, Any]:
        """Metadatos reales con ffprobe (formato y flujos), en JSON."""
        argv = [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            rel_path,
        ]
        result = self.run(argv, cwd, title=f"ffprobe {rel_path}", timeout_s=60)
        if not result.ok:
            raise MediaRunError(f"ffprobe no puede leer el archivo: {result.failure()}", result)
        try:
            data: dict[str, Any] = json.loads(result.output[result.output.index("{") :])
        except ValueError as exc:
            raise MediaRunError("ffprobe devolvió una salida no válida", result) from exc
        return data
