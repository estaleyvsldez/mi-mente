"""Ejecución de una tarea por su agente.

1. Comprueba que el agente está autorizado a usar la acción.
2. Prepara el **contexto de memoria**: recuerdos compartidos más la memoria privada del propio
   agente (nunca la privada de otros agentes).
3. Ejecuta la herramienta, compone el informe, hace la revisión o llama a un modelo a través del
   **Model Router** (estrategia según la complejidad, con el presupuesto de tokens de la misión).
4. Devuelve un :class:`Outcome`: completada, fallida (reintentable o no) o bloqueada (sin modelo,
   sin herramienta o sin presupuesto). Nunca se simula un resultado.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from stanley.missions.agents import AgentSpec
from stanley.missions.planner import MODEL, REPORT, REVIEW
from stanley.missions.review import review_mission
from stanley.missions.tools import TOOLS, ReportParams, ToolContext, ToolFailure, report_write
from stanley.missions.workspace import WorkspaceError

COMPLEXITY = {"simple": "simple", "medium": "normal", "complex": "complex"}
NO_MODEL_MARKERS = (
    "No hay ningún proveedor utilizable",
    "No hay modelos registrados",
    "Ningún modelo compatible",
)


@dataclass
class Outcome:
    status: str  # COMPLETED | FAILED | BLOCKED
    output: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    claims: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""
    error_kind: str = ""
    retryable: bool = False
    tokens: int = 0
    model: str | None = None
    cost_usd: float | None = None
    memory_used: list[str] = field(default_factory=list)

    def result(self) -> dict[str, Any]:
        return {
            "data": self.data,
            "claims": self.claims,
            "evidence": self.evidence,
            "memory_used": self.memory_used,
        }


class AgentRuntime:
    def __init__(self, router: Any, memory: Any) -> None:
        self.router = router  # ModelRouter o None
        self.memory = memory  # MemoryEngine (MissionMemory + AgentMemory) o None

    # --- memoria ----------------------------------------------------------------------------
    def memory_context(self, agent: AgentSpec, query: str) -> list[dict[str, Any]]:
        if self.memory is None or not hasattr(self.memory, "agent_context"):
            return []
        try:
            return list(self.memory.agent_context(agent.id, query, limit=5))
        except Exception:  # la memoria nunca bloquea una misión
            return []

    # --- ejecución --------------------------------------------------------------------------
    def execute(
        self,
        agent: AgentSpec | None,
        task: dict[str, Any],
        mission: dict[str, Any],
        ctx: ToolContext,
        tasks: dict[str, dict[str, Any]],
        tokens_left: int,
    ) -> Outcome:
        if agent is None:
            return Outcome("FAILED", error="Agente no registrado", error_kind="permission")
        action = task["action"]
        if action not in {REPORT, REVIEW, MODEL, "external.blocked"} and not agent.can_use(action):
            return Outcome(
                "FAILED",
                error=f"{agent.name} no está autorizado a usar {action}",
                error_kind="permission",
            )
        memory = self.memory_context(agent, task["objective"])
        try:
            outcome = self._dispatch(agent, task, mission, ctx, tasks, memory, tokens_left)
        except (WorkspaceError, PermissionError) as exc:
            outcome = Outcome("FAILED", error=str(exc), error_kind="permission")
        except FileNotFoundError as exc:
            outcome = Outcome("FAILED", error=str(exc), error_kind="not_found")
        except ToolFailure as exc:
            outcome = Outcome("FAILED", error=str(exc), error_kind="tool", retryable=exc.retryable)
        except (OSError, TimeoutError) as exc:
            outcome = Outcome(
                "FAILED", error=f"{type(exc).__name__}: {exc}", error_kind="os", retryable=True
            )
        outcome.memory_used = [m["id"] for m in memory]
        return outcome

    def _dispatch(
        self,
        agent: AgentSpec,
        task: dict[str, Any],
        mission: dict[str, Any],
        ctx: ToolContext,
        tasks: dict[str, dict[str, Any]],
        memory: list[dict[str, Any]],
        tokens_left: int,
    ) -> Outcome:
        action = task["action"]
        if action == "external.blocked":
            return Outcome("BLOCKED", error=task["objective"], error_kind="no_tool")
        if action == REPORT:
            return self._report(task, mission, ctx, tasks)
        if action == REVIEW:
            return self._review(task, ctx, tasks)
        if action == MODEL:
            return self._model(agent, task, mission, ctx, tasks, memory, tokens_left)
        return self._tool(task, ctx)

    def _tool(self, task: dict[str, Any], ctx: ToolContext) -> Outcome:
        tool = TOOLS[task["action"]]
        ok, reason = tool.available()
        if not ok:
            return Outcome(
                "BLOCKED", error=f"Herramienta no disponible: {reason}", error_kind="unavailable"
            )
        try:
            params = tool.params.model_validate(task["params"])
        except ValidationError as exc:
            return Outcome(
                "FAILED",
                error=f"Parámetros inválidos: {exc.errors()[0]['msg']}",
                error_kind="validation",
            )
        out = tool.run(params, ctx)
        return Outcome("COMPLETED", out.summary, out.data, out.claims, out.evidence)

    def _report(
        self,
        task: dict[str, Any],
        mission: dict[str, Any],
        ctx: ToolContext,
        tasks: dict[str, dict[str, Any]],
    ) -> Outcome:
        lines = [
            f"# {mission['name']}",
            "",
            f"**Objetivo:** {mission['objective']}",
            "",
            "| Tarea | Agente | Estado | Resultado |",
            "|---|---|---|---|",
        ]
        for dep in task["depends_on"]:
            t = tasks[dep]
            detail = (t["output"] or t["error"] or t["blocked_reason"]).replace("\n", " ")
            lines.append(
                f"| {dep} · {t['title']} | {t['agent_id']} | {t['status']} | {detail[:300]} |"
            )
        for dep in task["depends_on"]:
            t = tasks[dep]
            data = t["result"].get("data", {})
            if t["status"] == "COMPLETED" and (findings := data.get("findings")):
                lines += ["", f"## Hallazgos de {t['title']}", ""]
                lines += [
                    f"- {f['severity']} · {f.get('cwe', '')} · {f['file']}:{f['line']} · "
                    f"{f['rule']}"
                    for f in findings[:50]
                ]
            if t["status"] == "COMPLETED" and t["action"] == MODEL:
                lines += ["", f"## {t['title']} (modelo {t['model_used']})", "", t["output"]]
        out = report_write(
            ReportParams(
                name=task["params"].get("name", "informe"), content="\n".join(lines) + "\n"
            ),
            ctx,
        )
        return Outcome("COMPLETED", out.summary, out.data, out.claims, out.evidence)

    def _review(
        self, task: dict[str, Any], ctx: ToolContext, tasks: dict[str, dict[str, Any]]
    ) -> Outcome:
        verdict = review_mission(tasks, ctx.workspace.root, reviewer_key=task["key"])
        return Outcome(
            "COMPLETED", verdict["verdict"], verdict, {"review_approved": verdict["approved"]}
        )

    def _model(
        self,
        agent: AgentSpec,
        task: dict[str, Any],
        mission: dict[str, Any],
        ctx: ToolContext,
        tasks: dict[str, dict[str, Any]],
        memory: list[dict[str, Any]],
        tokens_left: int,
    ) -> Outcome:
        if self.router is None:
            return Outcome(
                "BLOCKED", error="El Model Router no está disponible", error_kind="no_model"
            )
        max_tokens = min(int(agent.limits["max_tokens"]), tokens_left)
        if max_tokens < 64:
            return Outcome(
                "BLOCKED",
                error="Presupuesto de tokens de la misión agotado",
                error_kind="token_budget",
            )
        from stanley.router import RouteRequest  # import local: evita ciclos al arrancar
        from stanley.router.context import ContextPacket

        previous = [
            f"{d} · {tasks[d]['title']}: {tasks[d]['output'][:1500]}"
            for d in task["depends_on"]
            if tasks[d]["status"] == "COMPLETED"
        ]
        packet = ContextPacket(
            objective=task["objective"],
            instructions=f"{agent.instructions}\nMisión: {mission['objective']}",
            context=[f"[{m['scope']}/{m['kind']}] {m['content'][:500]}" for m in memory],
            previous_results=previous[-6:],
            constraints=[
                "No inventes datos ni resultados",
                "Responde en español",
                "No propongas acciones de nivel 3 como hechas",
            ],
            response_format="Markdown claro y conciso",
        )
        start = time.perf_counter()
        result = self.router.route(
            RouteRequest(
                task_type=agent.task_type,
                strategy="specific" if agent.model_key else agent.model_strategy,  # type: ignore[arg-type]
                model=agent.model_key,
                packet=packet,
                max_tokens=max_tokens,
                complexity=COMPLEXITY.get(mission["complexity"], "auto"),  # type: ignore[arg-type]
                actor=f"agent:{agent.id}",
                origin="missions",
            )
        )
        if result["status"] != "completed":
            message = str(result.get("message", ""))
            blocked = any(m in message for m in NO_MODEL_MARKERS) or result["status"] in {
                "needs_approval",
                "rejected",
            }
            return Outcome(
                "BLOCKED" if blocked else "FAILED",
                error=f"Model Router: {message}",
                error_kind="no_model" if blocked else "model",
                retryable=not blocked,
            )
        text = str(result["result"])
        usage = result["usage"]
        outcome = Outcome(
            "COMPLETED",
            text,
            {
                "reason": result["reason"][:4],
                "latency_s": round(time.perf_counter() - start, 2),
                "switches": result["switches"],
            },
            tokens=int(usage["input_tokens"]) + int(usage["output_tokens"]),
            model=result["model"],
            cost_usd=result["cost"]["usd"],
        )
        save_as = task["params"].get("save_as")
        if save_as:
            from stanley.missions.tools import WriteParams, files_create

            saved = files_create(WriteParams(path=save_as, content=text), ctx)
            outcome.evidence = saved.evidence
        return outcome


def workspace_path(home: Path, mission_id: str) -> Path:
    return home / "workspaces" / "missions" / mission_id
