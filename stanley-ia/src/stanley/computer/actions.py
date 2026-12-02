"""Action Executor: catálogo cerrado de acciones del ordenador, su nivel de riesgo y su
ejecución a través del recorrido de protección del Security Engine (:class:`ToolGuard`).

======================  ============================================================  ========
Acción                  Qué hace                                                       Nivel
======================  ============================================================  ========
``files.list``          Listar una carpeta                                             1
``files.read``          Leer un archivo de texto (contenido = datos no confiables)     1
``files.write``         Crear o modificar un archivo                                   1 / 2*
``files.mkdir``         Crear una carpeta                                              1
``files.move``          Mover o renombrar                                              1 / 2*
``files.delete``        Borrar un archivo / una carpeta o algo importante              2 / 3
``terminal.run``        Ejecutar un comando permitido (sin shell, en el sandbox)       1-3**
``process.start``       Arrancar un proceso gestionado (p. ej. un servidor local)      1-3**
``process.stop``        Detener un proceso gestionado                                  1
``http.request``        Petición a un proceso gestionado (solo 127.0.0.1)              1
``app.open``            Abrir una aplicación del escritorio                            2
``screen.capture``      Capturar la pantalla                                           2
======================  ============================================================  ========

\\* nivel 2 fuera del espacio de trabajo o con archivos de configuración críticos.
\\** el que asigne la política de comandos; con red, como mínimo 2 (salvo dependencias ya
autorizadas).
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from stanley.computer.apps import ApplicationController
from stanley.computer.errors import ActionError
from stanley.computer.files import FileManager
from stanley.computer.processes import ProcessManager, free_port
from stanley.computer.screen import ScreenAnalyzer
from stanley.computer.terminal import TerminalManager
from stanley.security import Level, Limits, SecretsManager
from stanley.security.sandbox import SandboxedProcess


class P(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PathP(P):
    path: str = Field(default=".", min_length=1, max_length=500)


class WriteP(P):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=2_000_000)
    overwrite: bool = False


class MoveP(P):
    src: str = Field(min_length=1, max_length=500)
    dst: str = Field(min_length=1, max_length=500)


class CommandP(P):
    command: str | list[str] = Field(min_length=1)
    cwd: str | None = Field(default=None, max_length=500)
    timeout_s: float = Field(default=120, ge=1, le=3600)
    network: bool = False
    expect_exit: int | None = 0
    # Salida que se conserva (la final). STANLEY DEV la amplía para leer todas las pruebas.
    keep_output: int = Field(default=20_000, ge=1000, le=500_000)
    # Límites del sandbox (Bloque 15: un render de vídeo necesita más CPU y archivos mayores).
    # Si no se indican, se usan los de ``Limits``; nunca superan estos máximos.
    cpu_s: int | None = Field(default=None, ge=1, le=7200)
    memory_mb: int | None = Field(default=None, ge=64, le=4096)
    file_mb: int | None = Field(default=None, ge=1, le=8192)


class StartP(P):
    name: str = Field(min_length=1, max_length=100)
    command: str | list[str] = Field(min_length=1)
    cwd: str | None = Field(default=None, max_length=500)
    port: int | str | None = None  # entero, "auto" o None
    health_path: str | None = Field(default=None, max_length=200)
    health_timeout_s: float = Field(default=20, ge=1, le=120)


class StopP(P):
    process_id: str = Field(min_length=1, max_length=40)


class HttpP(P):
    port: int = Field(ge=1, le=65535)
    method: str = Field(default="GET", pattern=r"^(GET|POST|PUT|PATCH|DELETE)$")
    path: str = Field(default="/", max_length=300)
    json_body: Any = None
    expect_status: int | None = Field(default=None, ge=100, le=599)


class AppP(P):
    app: str = Field(min_length=1, max_length=40)
    target: str | None = Field(default=None, max_length=500)


class NoP(P):
    pass


@dataclass
class ExecContext:
    task_id: str | None
    step_key: str
    actor: str  # quién pidió la tarea (persona responsable)
    cwd: Path
    cancel: threading.Event
    timeout_s: float
    context: dict[str, Any] = field(default_factory=dict)
    on_process: Callable[[SandboxedProcess | None], None] = lambda _: None


@dataclass(frozen=True)
class Assessment:
    level: int
    reason: str
    permission: Level
    executed: str  # descripción concreta de lo que se va a ejecutar
    argv: list[str] = field(default_factory=list)
    threats: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class Action:
    id: str
    description: str
    params: type[P]
    assess: Callable[[Any, ExecContext], Assessment]
    run: Callable[[Any, ExecContext, Assessment], dict[str, Any]]


class ActionExecutor:
    def __init__(
        self,
        files: FileManager,
        terminal: TerminalManager,
        processes: ProcessManager,
        apps: ApplicationController,
        screen: ScreenAnalyzer,
        secrets: SecretsManager,
    ) -> None:
        self.files = files
        self.terminal = terminal
        self.processes = processes
        self.apps = apps
        self.screen = screen
        self.secrets = secrets
        self.actions: dict[str, Action] = {
            a.id: a
            for a in (
                Action("files.list", "Listar una carpeta", PathP, self._a_list, self._r_list),
                Action("files.read", "Leer un archivo", PathP, self._a_read, self._r_read),
                Action("files.write", "Crear o modificar", WriteP, self._a_write, self._r_write),
                Action("files.mkdir", "Crear una carpeta", PathP, self._a_mkdir, self._r_mkdir),
                Action("files.move", "Mover o renombrar", MoveP, self._a_move, self._r_move),
                Action("files.delete", "Borrar", PathP, self._a_delete, self._r_delete),
                Action("terminal.run", "Ejecutar un comando", CommandP, self._a_cmd, self._r_cmd),
                Action(
                    "process.start", "Arrancar un proceso", StartP, self._a_start, self._r_start
                ),
                Action("process.stop", "Detener un proceso", StopP, self._a_stop, self._r_stop),
                Action("http.request", "Petición HTTP local", HttpP, self._a_http, self._r_http),
                Action("app.open", "Abrir una aplicación", AppP, self._a_app, self._r_app),
                Action(
                    "screen.capture", "Capturar la pantalla", NoP, self._a_screen, self._r_screen
                ),
            )
        }

    def catalog(self) -> list[dict[str, Any]]:
        return [
            {"id": a.id, "description": a.description, "params": a.params.model_json_schema()}
            for a in self.actions.values()
        ]

    def parse(self, action_id: str, params: dict[str, Any]) -> tuple[Action, P]:
        action = self.actions.get(action_id)
        if action is None:
            raise ActionError(f"Acción desconocida: {action_id}", kind="denied")
        try:
            return action, action.params.model_validate(params)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in e['loc']) or 'params'}: {e['msg']}"
                for e in exc.errors()
            )
            raise ActionError(f"Parámetros inválidos para {action_id}: {problems}") from None

    # --- utilidades ------------------------------------------------------------------------
    def _cwd(self, raw: str | None, ctx: ExecContext) -> Path:
        return self.files.resolve(raw, base=ctx.cwd) if raw else ctx.cwd

    def _write_level(self, path: Path, exists: bool) -> tuple[int, str]:
        if self.files.is_critical(path):
            where = "fuera del espacio de trabajo" if not self.files.in_workspace(path) else ""
            return 2, f"Archivo de configuración importante o {where}".strip()
        return 1, "Modificar un archivo del espacio de trabajo" if exists else "Crear un archivo"

    def _command(
        self, command: str | list[str], cwd: Path, network: bool
    ) -> tuple[int, str, list[str], list[dict[str, Any]]]:
        decision, argv = self.terminal.check(command, cwd)
        if not decision.allowed:
            raise ActionError(
                decision.reason,
                kind="denied",
                data={"category": decision.category, "threats": decision.threats},
            )
        level, reason = decision.level, decision.reason
        if network and level < 2 and decision.reason != "Dependencias autorizadas":
            level, reason = 2, f"{reason}; con acceso a la red"
        return level, reason, argv, decision.threats

    # --- archivos --------------------------------------------------------------------------
    def _a_list(self, p: PathP, ctx: ExecContext) -> Assessment:
        path = self.files.resolve(p.path, ctx.cwd)
        return Assessment(1, "Solo lectura", Level.READ, f"listar {self.files.rel(path)}")

    def _r_list(self, p: PathP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        data = self.files.list(p.path, ctx.cwd)
        return {"summary": f"{data['total']} elementos en {data['path']}", **data}

    def _a_read(self, p: PathP, ctx: ExecContext) -> Assessment:
        path = self.files.resolve(p.path, ctx.cwd)
        return Assessment(1, "Solo lectura", Level.READ, f"leer {self.files.rel(path)}")

    def _r_read(self, p: PathP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        data = self.files.read(p.path, ctx.cwd)
        data["content"] = self.secrets.redact(data["content"])
        note = " (posible inyección de instrucciones: se trata solo como datos)"
        flagged = data["threats"]["detected"]
        return {
            "summary": f"Leído {data['path']} ({data['bytes']} bytes){note if flagged else ''}",
            **data,
        }

    def _a_write(self, p: WriteP, ctx: ExecContext) -> Assessment:
        path = self.files.resolve(p.path, ctx.cwd)
        exists = path.exists()
        if exists and not p.overwrite:
            raise ActionError(f"{p.path} ya existe (overwrite=false)")
        level, reason = self._write_level(path, exists)
        verb = "modificar" if exists else "crear"
        return Assessment(level, reason, Level.WRITE, f"{verb} {self.files.rel(path)}")

    def _r_write(self, p: WriteP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        data = self.files.write(p.path, p.content, overwrite=p.overwrite, base=ctx.cwd)
        verb = "Creado" if data["created"] else "Modificado"
        return {"summary": f"{verb} {data['path']} ({data['bytes']} bytes)", **data}

    def _a_mkdir(self, p: PathP, ctx: ExecContext) -> Assessment:
        path = self.files.resolve(p.path, ctx.cwd)
        return Assessment(
            1, "Crear una carpeta", Level.WRITE, f"crear carpeta {self.files.rel(path)}"
        )

    def _r_mkdir(self, p: PathP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        data = self.files.mkdir(p.path, ctx.cwd)
        return {
            "summary": f"Carpeta {data['path']} {'creada' if data['created'] else 'ya existía'}",
            **data,
        }

    def _a_move(self, p: MoveP, ctx: ExecContext) -> Assessment:
        src = self.files.resolve(p.src, ctx.cwd)
        dst = self.files.resolve(p.dst, ctx.cwd)
        inside = self.files.in_workspace(src) and self.files.in_workspace(dst)
        level = 1 if inside and not self.files.is_critical(src) else 2
        reason = "Dentro del espacio de trabajo" if level == 1 else "Fuera del espacio de trabajo"
        return Assessment(
            level, reason, Level.WRITE, f"mover {self.files.rel(src)} → {self.files.rel(dst)}"
        )

    def _r_move(self, p: MoveP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        data = self.files.move(p.src, p.dst, ctx.cwd)
        return {"summary": f"Movido {data['from']} → {data['to']}", **data}

    def _a_delete(self, p: PathP, ctx: ExecContext) -> Assessment:
        path = self.files.resolve(p.path, ctx.cwd)
        important = path.is_dir() or self.files.is_critical(path)
        level = 3 if important else 2
        reason = (
            "Borrar una carpeta o un archivo importante es irreversible"
            if important
            else "Borrar un archivo es irreversible"
        )
        return Assessment(level, reason, Level.WRITE, f"borrar {self.files.rel(path)}")

    def _r_delete(self, p: PathP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        data = self.files.delete(p.path, ctx.cwd)
        return {"summary": f"Borrado {data['path']} ({data['items_removed']} elementos)", **data}

    # --- terminal --------------------------------------------------------------------------
    def _a_cmd(self, p: CommandP, ctx: ExecContext) -> Assessment:
        cwd = self._cwd(p.cwd, ctx)
        level, reason, argv, threats = self._command(p.command, cwd, p.network)
        shown = " ".join(argv)
        return Assessment(level, reason, Level.EXECUTE, shown, argv, threats)

    def _r_cmd(self, p: CommandP, ctx: ExecContext, a: Assessment) -> dict[str, Any]:
        cwd = self._cwd(p.cwd, ctx)
        base = Limits()
        limits = Limits(
            timeout_s=min(p.timeout_s, ctx.timeout_s),
            network=p.network,
            cpu_s=p.cpu_s or base.cpu_s,
            memory_mb=p.memory_mb or base.memory_mb,
            file_mb=p.file_mb or base.file_mb,
        )
        result = self.terminal.run(
            a.argv, cwd, limits=limits, cancel=ctx.cancel, on_start=ctx.on_process
        )
        ctx.on_process(None)
        data = {
            "exit_code": result.returncode,
            "output": result.output[-p.keep_output :],
            "duration_s": result.duration_s,
            "isolation": result.isolation,
        }
        if result.cancelled:
            raise ActionError("Cancelado durante la ejecución", kind="cancelled", data=data)
        if result.timed_out:
            raise ActionError(
                f"Tiempo límite agotado ({limits.timeout_s:g} s)", kind="timeout", data=data
            )
        if p.expect_exit is not None and result.returncode != p.expect_exit:
            tail = result.output.strip().splitlines()[-15:]
            raise ActionError(
                f"El comando terminó con código {result.returncode}:\n" + "\n".join(tail),
                kind="code",
                data=data,
            )
        return {"summary": f"Código de salida {result.returncode} en {result.duration_s} s", **data}

    # --- procesos --------------------------------------------------------------------------
    def _a_start(self, p: StartP, ctx: ExecContext) -> Assessment:
        cwd = self._cwd(p.cwd, ctx)
        command = p.command if isinstance(p.command, str) else list(p.command)
        level, reason, argv, threats = self._command(command, cwd, False)
        return Assessment(level, reason, Level.EXECUTE, " ".join(argv), argv, threats)

    def _r_start(self, p: StartP, ctx: ExecContext, a: Assessment) -> dict[str, Any]:
        cwd = self._cwd(p.cwd, ctx)
        port: int | None = None
        argv = list(a.argv)
        if p.port is not None:
            port = free_port() if p.port == "auto" else int(p.port)
            argv = [arg.replace("{port}", str(port)) for arg in argv]
        info = self.processes.start(
            p.name, argv, cwd, actor=ctx.actor, task_id=ctx.task_id, port=port
        )
        ctx.context.update({"process_id": info["id"], "port": port, "url": info["url"]})
        health = None
        if p.health_path and port is not None:
            try:
                health = self.processes.wait_healthy(
                    port, p.health_path, timeout=p.health_timeout_s
                )
            except ActionError as exc:
                logs = self.processes.logs(info["id"], tail=20, redact=self.secrets.redact)
                self.processes.stop(info["id"])
                raise ActionError(f"{exc}\nRegistro del proceso:\n{logs}", kind=exc.kind) from exc
        summary = f"{p.name} en marcha (PID {info['pid']}" + (f", puerto {port})" if port else ")")
        return {"summary": summary, "process": self.processes.get(info["id"]), "health": health}

    def _a_stop(self, p: StopP, ctx: ExecContext) -> Assessment:
        return Assessment(
            1, "Detener un proceso gestionado", Level.EXECUTE, f"detener {p.process_id}"
        )

    def _r_stop(self, p: StopP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        info = self.processes.stop(p.process_id)
        return {"summary": f"{info['name']}: {info['status']}", "process": info}

    def _a_http(self, p: HttpP, ctx: ExecContext) -> Assessment:
        return Assessment(
            1,
            "Petición local a un proceso gestionado",
            Level.EXECUTE,
            f"{p.method} http://127.0.0.1:{p.port}{p.path}",
        )

    def _r_http(self, p: HttpP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        result = self.processes.http(p.port, p.method, p.path, p.json_body)
        if p.expect_status is not None and result["status"] != p.expect_status:
            raise ActionError(
                f"{p.method} {p.path}: se esperaba {p.expect_status} y llegó {result['status']}: "
                f"{json.dumps(result['body'], ensure_ascii=False)[:300]}",
                kind="code",
            )
        return {"summary": f"{p.method} {p.path} → {result['status']}", **result}

    # --- escritorio ------------------------------------------------------------------------
    def _a_app(self, p: AppP, ctx: ExecContext) -> Assessment:
        argv = self.apps.command(p.app, p.target)
        if p.target and "://" not in p.target:
            self.files.resolve(p.target, ctx.cwd)
        return Assessment(2, "Actúa sobre el escritorio", Level.EXECUTE, " ".join(argv), argv)

    def _r_app(self, p: AppP, ctx: ExecContext, a: Assessment) -> dict[str, Any]:
        info = self.processes.start(
            f"app:{p.app}", a.argv, ctx.cwd, actor=ctx.actor, task_id=ctx.task_id
        )
        return {"summary": f"Abierta {p.app} (PID {info['pid']})", "process": info}

    def _a_screen(self, p: NoP, ctx: ExecContext) -> Assessment:
        info = self.screen.describe()
        if not info["capture_available"]:
            raise ActionError(f"Captura no disponible: {info['reason']}", kind="unavailable")
        return Assessment(
            2, "La pantalla puede mostrar información privada", Level.EXECUTE, "capturar pantalla"
        )

    def _r_screen(self, p: NoP, ctx: ExecContext, _: Assessment) -> dict[str, Any]:
        data = self.screen.capture(self.files.workspace / "capturas")
        return {"summary": f"Captura guardada ({data.get('width')}×{data.get('height')})", **data}
