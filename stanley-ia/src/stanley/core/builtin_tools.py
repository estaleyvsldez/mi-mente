"""Herramientas de CORE que no dependen del backend: capacidades, módulos y puente con CYBER.

El puente con CYBER respeta sus permisos: CORE **no crea autorizaciones** (solo busca una vigente)
y las operaciones activas devuelven ``needs_approval`` con la confirmación de CYBER, que solo una
persona puede dar.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from stanley.core.modules import ModuleCoordinator, ModuleUnavailable
from stanley.core.reasoning import ReasoningCoordinator
from stanley.core.tools import (
    NoParams,
    ToolContext,
    ToolError,
    ToolManager,
    ToolParams,
    ToolResult,
    ToolSpec,
)
from stanley.kernel import Level


class AuthorizationParams(ToolParams):
    target: str = Field(min_length=1, max_length=500)
    operation: Literal["passive_local", "passive_remote", "active"]


class RunCheckParams(ToolParams):
    check_id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    target: str = Field(min_length=1, max_length=500)
    authorization_id: str = Field(min_length=5, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)
    confirmation_id: str | None = Field(default=None, max_length=64)


class KbParams(ToolParams):
    query: str = Field(min_length=1, max_length=100)


class RememberParams(ToolParams):
    content: str = Field(min_length=3, max_length=2000)


class MemorySearchParams(ToolParams):
    query: str = Field(min_length=1, max_length=500)


class MemoryProjectParams(ToolParams):
    project: str = Field(min_length=1, max_length=200)


class MissionParams(ToolParams):
    goal: str = Field(min_length=5, max_length=4000)


class ComputerParams(ToolParams):
    objective: str = Field(min_length=3, max_length=2000)


class DevParams(ToolParams):
    idea: str = Field(min_length=10, max_length=10_000)


class QuantParams(ToolParams):
    question: str = Field(min_length=3, max_length=4000)


class MediaParams(ToolParams):
    request: str = Field(min_length=3, max_length=4000)


class ReportParams(ToolParams):
    run_id: str | None = Field(default=None, max_length=64)


def register_builtin_tools(
    tools: ToolManager, modules: ModuleCoordinator, reasoning: ReasoningCoordinator
) -> None:
    for spec in (
        *_system_specs(tools, modules, reasoning),
        *_cyber_specs(modules),
        *_memory_specs(modules),
        *_mission_specs(modules),
        *_computer_specs(modules),
        *_dev_specs(modules),
        *_quant_specs(modules),
        *_media_specs(modules),
    ):
        tools.register(spec)


def _system_specs(
    tools: ToolManager, modules: ModuleCoordinator, reasoning: ReasoningCoordinator
) -> tuple[ToolSpec, ...]:
    def capabilities(_: NoParams, ctx: ToolContext) -> ToolResult:
        data = {
            "modules": modules.status(),
            "tools": [t["id"] for t in tools.describe()],
            "model_providers": reasoning.providers(),
        }
        available = [m["name"] for m in data["modules"] if m["status"] == "available"]
        return ToolResult(
            data,
            f"Módulos disponibles: {', '.join(available) or 'ninguno'}; "
            f"{len(data['tools'])} herramientas; "
            f"{len(data['model_providers'])} proveedores de modelos conectados",
            {"verified": True, "detail": "leído del registro real de módulos"},
        )

    def module_list(_: NoParams, ctx: ToolContext) -> ToolResult:
        status = modules.status()
        available = sum(m["status"] == "available" for m in status)
        return ToolResult(
            status,
            f"{available} de {len(status)} módulos disponibles",
            {"verified": True, "detail": "ModuleRegistry"},
        )

    return (
        ToolSpec(
            "system.capabilities",
            "Capacidades reales",
            "Módulos, herramientas y proveedores de modelos realmente disponibles",
            NoParams,
            "{modules, tools, model_providers}",
            Level.N0,
            "low",
            5,
            "core",
            capabilities,
        ),
        ToolSpec(
            "system.modules",
            "Registro de módulos",
            "Estado de cada módulo según el registro real",
            NoParams,
            "lista de módulos",
            Level.N0,
            "low",
            5,
            "core",
            module_list,
        ),
    )


def _cyber_specs(modules: ModuleCoordinator) -> tuple[ToolSpec, ...]:
    def cyber_available() -> tuple[bool, str]:
        ok = modules.is_available("cyber")
        return ok, "" if ok else "STANLEY CYBER no está registrado"

    def find_authorization(params: AuthorizationParams, ctx: ToolContext) -> ToolResult:
        found = modules.cyber().find_authorization(params.target, params.operation)
        if found is None:
            raise LookupError(
                f"No hay una autorización CYBER vigente para {params.target} "
                f"(operación {params.operation}). CORE no crea autorizaciones: créala tú con "
                "POST /api/v1/cyber/authorizations y vuelve a intentarlo."
            )
        return ToolResult(
            {"id": found["id"], "title": found["title"]},
            f"Autorización «{found['title']}»",
            {"verified": True, "detail": f"autorización {found['id']} vigente"},
        )

    def run_check(params: RunCheckParams, ctx: ToolContext) -> ToolResult:
        run = dict(
            modules.cyber().run_check(
                params.check_id,
                params.target,
                params.authorization_id,
                actor=ctx.actor,
                params=params.params,
                confirmation_id=params.confirmation_id,
            )
        )
        return _run_result(run)

    def verify_run(result: ToolResult, params: Any) -> tuple[bool, str]:
        report = modules.cyber().report(result.data["run_id"])
        runs = report.get("runs", [])
        ok = bool(runs) and runs[0].get("status") == "completed"
        return (
            ok,
            f"CYBER registra la ejecución {result.data['run_id']} como "
            f"{runs[0].get('status') if runs else 'inexistente'}",
        )

    def report(params: ReportParams, ctx: ToolContext) -> ToolResult:
        built = dict(modules.cyber().report(params.run_id))
        posture = built["posture"]
        return ToolResult(
            {"markdown": built["markdown"], "posture": posture, "runs": len(built["runs"])},
            f"Informe: riesgo {posture['risk_level']}, "
            f"{posture['open_findings']} hallazgos abiertos",
            {
                "verified": bool(built.get("markdown")),
                "detail": f"informe con {len(built['runs'])} ejecuciones",
            },
        )

    def status(_: NoParams, ctx: ToolContext) -> ToolResult:
        state = dict(modules.cyber().status())
        posture = state["posture"]
        return ToolResult(
            state,
            f"Riesgo {posture['risk_level']}; {posture['open_findings']} hallazgos abiertos",
            {"verified": True, "detail": "estado leído de STANLEY CYBER"},
        )

    def kb_search(params: KbParams, ctx: ToolContext) -> ToolResult:
        entries = list(modules.cyber().kb_search(params.query))
        summary = "; ".join(f"{e['id']}: {e['title']}" for e in entries[:5]) or "sin resultados"
        return ToolResult(
            entries[:20],
            summary,
            {"verified": True, "detail": f"{len(entries)} entradas con fuente"},
        )

    return (
        ToolSpec(
            "cyber.authorization",
            "Buscar autorización CYBER",
            "Busca una autorización VIGENTE (no la crea)",
            AuthorizationParams,
            "{id, title}",
            Level.N0,
            "low",
            10,
            "cyber",
            find_authorization,
            cyber_available,
        ),
        ToolSpec(
            "cyber.run_check",
            "Ejecutar comprobación CYBER",
            "Ejecuta una comprobación de "
            "STANLEY CYBER bajo una autorización existente (las activas piden confirmación)",
            RunCheckParams,
            "{run_id, findings, inventory, explanation}",
            Level.N1,
            "medium",
            60,
            "cyber",
            run_check,
            cyber_available,
            verify_run,
        ),
        ToolSpec(
            "cyber.report",
            "Informe de seguridad",
            "Informe de STANLEY CYBER",
            ReportParams,
            "{markdown, posture, runs}",
            Level.N0,
            "low",
            20,
            "cyber",
            report,
            cyber_available,
        ),
        ToolSpec(
            "cyber.status",
            "Estado de seguridad",
            "Postura de seguridad de STANLEY CYBER",
            NoParams,
            "estado",
            Level.N0,
            "low",
            10,
            "cyber",
            status,
            cyber_available,
        ),
        ToolSpec(
            "cyber.kb_search",
            "Base de conocimientos",
            "Busca en CWE/OWASP/ATT&CK/CVE",
            KbParams,
            "entradas con fuente",
            Level.N0,
            "low",
            10,
            "cyber",
            kb_search,
            cyber_available,
        ),
    )


def _run_result(run: dict[str, Any]) -> ToolResult:
    """Traduce una ejecución de CYBER a resultado de herramienta (o error si no se completó)."""
    status = run["status"]
    if status == "confirmation_required":
        conf = run["confirmation"]
        return ToolResult(
            {"run_id": run["id"]},
            "Pendiente de confirmación humana",
            needs_approval={
                "kind": "cyber",
                "confirmation_id": conf["id"],
                "summary": conf["summary"],
                "expires_at": conf["expires_at"],
            },
        )
    if status == "denied":
        raise PermissionError(f"CYBER denegó la operación: {run.get('error')}")
    if status != "completed":
        raise ToolError(f"CYBER: {status}: {run.get('error')}")
    return ToolResult(
        {
            "run_id": run["id"],
            "findings": len(run["findings"]),
            "inventory": run.get("inventory"),
            "explanation": run.get("explanation"),
        },
        f"{len(run['findings'])} hallazgos ({run['check_id']})"
        + (
            f"; puertos abiertos: {run['inventory']['open']}"
            if isinstance(run.get("inventory"), dict) and "open" in run["inventory"]
            else ""
        ),
        {"run_id": run["id"]},
    )


def _memory_specs(modules: ModuleCoordinator) -> tuple[ToolSpec, ...]:
    """Puente con STANLEY MEMORY. Los recuerdos devueltos son DATOS para el usuario y el contexto;
    CORE nunca los convierte en acciones."""

    def memory_available() -> tuple[bool, str]:
        ok = modules.is_available("memory")
        return ok, "" if ok else "STANLEY MEMORY no está registrado"

    def remember(params: RememberParams, ctx: ToolContext) -> ToolResult:
        result = dict(
            modules.memory().remember_from_user(
                params.content, actor=ctx.actor, source_ref=f"mission:{ctx.mission_id}"
            )
        )
        memory = result["memory"]
        labels = {
            "created": "Guardado",
            "duplicate": "Ya lo recordaba (confirmado)",
            "near_duplicate": "Ya lo recordaba casi igual (confirmado)",
            "updated": "Guardado; sustituye a información anterior",
            "conflict": "Guardado, pero contradice a otro recuerdo: revísalo en /memoria",
        }
        return ToolResult(
            {
                "id": memory["id"],
                "scope": memory["scope"],
                "kind": memory["kind"],
                "outcome": result["outcome"],
            },
            f"{labels.get(result['outcome'], 'Guardado')} como {memory['scope']}/{memory['kind']}",
        )

    def verify_remember(result: ToolResult, params: Any) -> tuple[bool, str]:
        ok = modules.memory().memory_exists(result.data["id"])
        return ok, f"recuerdo {result.data['id']} {'existe' if ok else 'NO existe'} al releerlo"

    def search(params: MemorySearchParams, ctx: ToolContext) -> ToolResult:
        found = [dict(r) for r in modules.memory().search_memories(params.query, limit=5)]
        items = [
            {
                "id": r["id"],
                "scope": r["scope"],
                "kind": r["kind"],
                "text": r["content"][:300],
                "score": r.get("score"),
                "status": r["status"],
                "source": r["source"],
            }
            for r in found
        ]
        lines = "; ".join(f"«{i['text'][:80]}»" for i in items[:3])
        return ToolResult(
            {"query": params.query, "items": items},
            f"{len(items)} recuerdo(s) sobre «{params.query}»" + (f": {lines}" if lines else ""),
            {"verified": True, "detail": "búsqueda real en STANLEY MEMORY"},
        )

    def project(params: MemoryProjectParams, ctx: ToolContext) -> ToolResult:
        data = dict(modules.memory().project_context(params.project))
        info = data["project"]
        memories = sum(len(v) for v in data["memories"].values())
        return ToolResult(
            data,
            f"Proyecto «{info['name']}» ({info['status']}): {len(data['pending_tasks'])} tareas "
            f"pendientes y {memories} recuerdo(s)",
            {"verified": True, "detail": "estado y tareas leídos de la base de datos"},
        )

    return (
        ToolSpec(
            "memory.remember",
            "Recordar",
            "Guarda en STANLEY MEMORY lo que el usuario pide recordar (clasificado y validado)",
            RememberParams,
            "{id, scope, kind, outcome}",
            Level.N1,
            "low",
            10,
            "memory",
            remember,
            memory_available,
            verify_remember,
        ),
        ToolSpec(
            "memory.search",
            "Buscar en la memoria",
            "Recuerdos relevantes (palabras clave + similitud)",
            MemorySearchParams,
            "{query, items}",
            Level.N0,
            "low",
            10,
            "memory",
            search,
            memory_available,
        ),
        ToolSpec(
            "memory.project",
            "Memoria de un proyecto",
            "Estado, tareas pendientes, recuerdos e historial de un proyecto",
            MemoryProjectParams,
            "{project, pending_tasks, memories, history}",
            Level.N0,
            "low",
            10,
            "memory",
            project,
            memory_available,
        ),
    )


def _mission_specs(modules: ModuleCoordinator) -> tuple[ToolSpec, ...]:
    """Puente con el MISSION ENGINE (contrato ``MissionEngine``): CORE delega los objetivos
    complejos. Los permisos de nivel 2 y 3 los sigue controlando el Mission Engine."""

    def available() -> tuple[bool, str]:
        ok = modules.is_available("mission_engine")
        return ok, "" if ok else "El Mission Engine no está registrado"

    def create(params: MissionParams, ctx: ToolContext) -> ToolResult:
        from stanley.contracts import MissionSpec

        engine = modules.missions()
        mission_id = engine.submit(MissionSpec(title=params.goal[:80], goal=params.goal))
        state = engine.status(mission_id)
        return ToolResult(
            {"mission_id": mission_id, "state": state.state, "detail": state.detail},
            f"Misión {mission_id} creada ({state.detail}). Síguela en /misiones",
        )

    def verify(result: ToolResult, params: Any) -> tuple[bool, str]:
        state = modules.missions().status(result.data["mission_id"])
        return True, f"la misión existe ({state.state})"

    return (
        ToolSpec(
            "missions.create",
            "Crear una misión",
            "Planifica un objetivo complejo y lo reparte entre agentes especializados",
            MissionParams,
            "{mission_id, state, detail}",
            Level.N1,
            "low",
            20,
            "mission_engine",
            create,
            available,
            verify,
        ),
    )


def _computer_specs(modules: ModuleCoordinator) -> tuple[ToolSpec, ...]:
    """Puente con el COMPUTER ENGINE (contrato ``ComputerAgent``). CORE solo INICIA la tarea; las
    autorizaciones de nivel 2 y 3 las sigue pidiendo el Computer Engine a una persona."""

    def available() -> tuple[bool, str]:
        ok = modules.is_available("computer")
        return ok, "" if ok else "El Computer Engine no está registrado"

    def start(params: ComputerParams, ctx: ToolContext) -> ToolResult:
        import json

        from stanley.contracts import ComputerAction

        outcome = modules.computer().execute(
            ComputerAction("task.start", {"objective": params.objective, "actor": ctx.actor})
        )
        if not outcome.ok:
            raise ToolError(outcome.error or "El Computer Engine rechazó la tarea")
        data = json.loads(outcome.output)
        return ToolResult(
            data,
            f"Tarea del ordenador {data['task_id']} iniciada ({data['status']}). "
            "Síguela en /ordenador",
        )

    def verify(result: ToolResult, params: Any) -> tuple[bool, str]:
        return bool(result.data.get("task_id")), f"la tarea existe ({result.data.get('status')})"

    return (
        ToolSpec(
            "computer.task",
            "Tarea en el ordenador",
            "Inicia una tarea del Computer Engine (archivos, comandos, procesos)",
            ComputerParams,
            "{task_id, status, steps}",
            Level.N1,
            "medium",
            20,
            "computer",
            start,
            available,
            verify,
        ),
    )


def _dev_specs(modules: ModuleCoordinator) -> tuple[ToolSpec, ...]:
    """Puente con STANLEY DEV (Bloque 13). CORE solo CREA el proyecto y lo pone en marcha: el
    motor se detiene para que una persona apruebe la especificación y la arquitectura antes de
    escribir código, y cada acción en el ordenador sigue las reglas del COMPUTER ENGINE."""

    def available() -> tuple[bool, str]:
        try:
            modules.dev()
        except ModuleUnavailable:
            return False, "STANLEY DEV no está registrado"
        return True, ""

    def request(params: DevParams, ctx: ToolContext) -> ToolResult:
        try:
            report = modules.dev().request_project(params.idea, ctx.actor)
        except Exception as exc:  # p. ej. actor no humano: se informa, no se oculta
            raise ToolError(str(exc)) from exc
        return ToolResult(dict(report.data), f"{report.summary}. Síguelo en /desarrollo")

    def verify(result: ToolResult, params: Any) -> tuple[bool, str]:
        return bool(result.data.get("id")), f"el proyecto existe ({result.data.get('status')})"

    return (
        ToolSpec(
            "dev.request",
            "Crear un proyecto de software",
            "STANLEY DEV analiza la idea, diseña la arquitectura y espera tu aprobación",
            DevParams,
            "{id, name, status, blocked_reason}",
            Level.N1,
            "low",
            20,
            "dev",
            request,
            available,
            verify,
        ),
    )


def _quant_specs(modules: ModuleCoordinator) -> tuple[ToolSpec, ...]:
    """Puente con STANLEY QUANT (Bloque 14): estado real del laboratorio. No ejecuta backtests sin
    datos ni inventa cifras: indica qué datos, estrategias y resultados existen."""

    def available() -> tuple[bool, str]:
        try:
            modules.quant()
        except ModuleUnavailable:
            return False, "STANLEY QUANT no está registrado"
        return True, ""

    def summary(params: QuantParams, ctx: ToolContext) -> ToolResult:
        report = modules.quant().lab_summary(params.question)
        return ToolResult(dict(report.data), f"{report.summary}. Laboratorio en /quant")

    def verify(result: ToolResult, params: Any) -> tuple[bool, str]:
        return "datasets" in result.data, "estado leído del laboratorio"

    return (
        ToolSpec(
            "quant.request",
            "Laboratorio cuantitativo",
            "Estado real de STANLEY QUANT: datos, estrategias, resultados y memoria",
            QuantParams,
            "{datasets, strategies, recent_runs, realtime}",
            Level.N0,
            "low",
            20,
            "quant",
            summary,
            available,
            verify,
        ),
    )


def _media_specs(modules: ModuleCoordinator) -> tuple[ToolSpec, ...]:
    """Puente con STANLEY MEDIA (Bloque 15): estado real del estudio. No produce ni publica nada
    desde CORE: indica qué se puede hacer en este equipo y qué depende de proveedores."""

    def available() -> tuple[bool, str]:
        try:
            modules.media()
        except ModuleUnavailable:
            return False, "STANLEY MEDIA no está registrado"
        return True, ""

    def summary(params: MediaParams, ctx: ToolContext) -> ToolResult:
        report = modules.media().studio_summary(params.request)
        return ToolResult(dict(report.data), f"{report.summary}. Estudio en /media")

    def verify(result: ToolResult, params: Any) -> tuple[bool, str]:
        return "projects" in result.data, "estado leído del estudio"

    return (
        ToolSpec(
            "media.request",
            "Estudio multimedia",
            "Estado real de STANLEY MEDIA: proyectos, capacidades locales y pendientes",
            MediaParams,
            "{projects, local_capabilities, pending}",
            Level.N0,
            "low",
            20,
            "media",
            summary,
            available,
            verify,
        ),
    )
