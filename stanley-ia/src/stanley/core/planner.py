"""Task Planner: convierte objetivos en planes ejecutables.

Para cada objetivo genera pasos con herramienta, parámetros, dependencias, prioridad, módulo
responsable y criterio de éxito. Los parámetros pueden referirse al resultado de un paso anterior
con ``{"$from": "s1", "key": "id"}``.

* Los objetivos que dependen de otros (p. ej. una tarea para un proyecto que se crea en la misma
  instrucción) se enlazan como dependencias reales.
* El orden de ejecución es topológico (se rechazan ciclos).
* :meth:`TaskPlanner.skip_dependents` actualiza el plan cuando un paso falla: sus dependientes
  pasan a ``SKIPPED`` (no se ejecutan sobre una base rota).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import Any

from stanley.core.models import Goal, Intent, PlanStep, StepStatus

CYBER_CHECKS = {
    "cyber.ports": ("tcp_ports", "active", "hosts", "host"),
    "cyber.web": ("web_headers", "passive_remote", "urls", "url"),
    "cyber.ssh": ("ssh_config_review", "passive_local", "paths", "path"),
    "cyber.logs": ("log_analysis", "passive_local", "paths", "path"),
    "cyber.permissions": ("file_permissions", "passive_local", "paths", "path"),
    "cyber.services": ("exposed_services", "passive_local", None, "local"),
    "cyber.stanley_config": ("stanley_config_review", "passive_local", None, "local"),
}


def slugify(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60]
    return slug if len(slug) >= 2 else f"proyecto-{slug or 'x'}"


def ref(step_id: str, key: str) -> dict[str, str]:
    return {"$from": step_id, "key": key}


class PlanError(ValueError):
    """Plan inválido (dependencia inexistente o ciclo)."""


class TaskPlanner:
    def __init__(self) -> None:
        self._steps: list[PlanStep] = []
        self._created_projects: dict[str, str] = {}  # nombre normalizado -> id del paso
        self._cyber_runs: list[str] = []

    # --- construcción ---------------------------------------------------------------------------
    def plan(self, intent: Intent) -> list[PlanStep]:
        self._steps, self._created_projects, self._cyber_runs = [], {}, []
        builders: dict[str, Callable[[Goal], object]] = {
            "system.status": self._system_status,
            "system.capabilities": lambda g: self._add(
                "Listar capacidades reales", "system.capabilities", {}
            ),
            "project.create": self._project_create,
            "project.list": lambda g: self._add("Listar proyectos", "projects.list", {}),
            "task.create": self._task_create,
            "task.list": self._task_list,
            "cyber.report": self._cyber_report,
            "cyber.status": lambda g: self._add(
                "Postura de seguridad", "cyber.status", {}, module="cyber"
            ),
            "computer.task": lambda g: self._add(
                "Iniciar la tarea en el ordenador",
                "computer.task",
                {"objective": g.entities["objective"]},
                module="computer",
                criteria="La tarea existe en el Computer Engine al consultarla",
            ),
            "quant.request": lambda g: self._add(
                "Consultar el laboratorio STANLEY QUANT",
                "quant.request",
                {"question": g.entities["question"]},
                module="quant",
                criteria="El estado se lee del laboratorio (sin cifras inventadas)",
            ),
            "media.request": lambda g: self._add(
                "Consultar el estudio STANLEY MEDIA",
                "media.request",
                {"request": g.entities["request"]},
                module="media",
                criteria="El estado se lee del estudio (sin producir ni publicar nada)",
            ),
            "dev.request": lambda g: self._add(
                "Crear el proyecto de software en STANLEY DEV",
                "dev.request",
                {"idea": g.entities["idea"]},
                module="dev",
                criteria="El proyecto existe en STANLEY DEV al consultarlo",
            ),
            "mission.create": lambda g: self._add(
                "Crear y lanzar la misión",
                "missions.create",
                {"goal": g.entities["goal"]},
                module="mission_engine",
                criteria="La misión existe en el Mission Engine al consultarla",
            ),
            "memory.remember": lambda g: self._add(
                "Guardar en la memoria",
                "memory.remember",
                {"content": g.entities["content"]},
                module="memory",
                criteria="El recuerdo existe en STANLEY MEMORY al volver a leerlo",
            ),
            "memory.search": lambda g: self._add(
                "Buscar en la memoria",
                "memory.search",
                {"query": g.entities["query"]},
                module="memory",
            ),
            "memory.project": lambda g: self._add(
                f"Recuperar la memoria del proyecto «{g.entities['project']}»",
                "memory.project",
                {"project": g.entities["project"]},
                module="memory",
            ),
            "knowledge.search": lambda g: self._add(
                "Buscar en la base de conocimientos",
                "cyber.kb_search",
                {"query": g.entities["query"]},
                module="cyber",
            ),
        }
        for goal in intent.goals:
            if goal.kind in CYBER_CHECKS:
                self._cyber_check(goal)
            elif goal.kind in builders:
                builders[goal.kind](goal)
            else:  # módulo registrado en el futuro sin herramienta de CORE todavía
                raise PlanError(f"CORE todavía no tiene herramientas para '{goal.kind}'")
        order(self._steps)  # valida dependencias y ciclos
        return self._steps

    def _add(
        self,
        title: str,
        tool: str,
        params: dict[str, Any],
        *,
        depends_on: list[str] | None = None,
        module: str = "core",
        criteria: str = "",
    ) -> str:
        step_id = f"s{len(self._steps) + 1}"
        self._steps.append(
            PlanStep(
                id=step_id,
                title=title,
                tool=tool,
                params=params,
                depends_on=depends_on or [],
                priority=len(self._steps) + 1,
                module=module,
                success_criteria=criteria or "La herramienta termina sin error y aporta evidencias",
            )
        )
        return step_id

    def _system_status(self, goal: Goal) -> None:
        self._add(
            "Comprobar el backend y la base de datos",
            "system.health",
            {},
            criteria="La base de datos responde",
        )
        self._add("Consultar el registro real de módulos", "system.modules", {})

    def _project_create(self, goal: Goal) -> None:
        name = str(goal.entities["name"])
        step = self._add(
            f"Crear el proyecto «{name}»",
            "projects.create",
            {"name": name, "slug": slugify(name)},
            criteria="El proyecto existe en la base de datos al volver a leerlo",
        )
        self._created_projects[slugify(name)] = step

    def _project_ref(self, name: str) -> tuple[dict[str, str], list[str]]:
        created = self._created_projects.get(slugify(name))
        if created:
            return ref(created, "id"), [created]
        find = self._add(
            f"Localizar el proyecto «{name}»",
            "projects.find",
            {"name": name},
            criteria="Existe un proyecto con ese nombre",
        )
        return ref(find, "id"), [find]

    def _task_create(self, goal: Goal) -> None:
        title = str(goal.entities["title"])
        project = goal.entities.get("project")
        if project is None and self._created_projects:
            created = list(self._created_projects.values())[-1]
            project_ref, deps = ref(created, "id"), [created]
        elif project is None:
            raise PlanError("La tarea necesita un proyecto (indícalo entre comillas)")
        else:
            project_ref, deps = self._project_ref(str(project))
        self._add(
            f"Crear la tarea «{title}»",
            "tasks.create",
            {"project_id": project_ref, "title": title},
            depends_on=deps,
            criteria="La tarea existe en el proyecto al volver a leerla",
        )

    def _task_list(self, goal: Goal) -> None:
        project_ref, deps = self._project_ref(str(goal.entities["project"]))
        self._add(
            "Listar las tareas del proyecto",
            "tasks.list",
            {"project_id": project_ref},
            depends_on=deps,
        )

    def _cyber_check(self, goal: Goal) -> None:
        check_id, operation, entity, prefix = CYBER_CHECKS[goal.kind]
        value = goal.entities[entity][0] if entity else None
        target = "local" if value is None else f"{prefix}:{value}"
        auth = self._add(
            f"Buscar autorización CYBER para {target}",
            "cyber.authorization",
            {"target": target, "operation": operation},
            module="cyber",
            criteria="Existe una autorización vigente que cubre el objetivo",
        )
        params: dict[str, Any] = {}
        if goal.kind == "cyber.ports" and goal.entities.get("ports"):
            params["ports"] = goal.entities["ports"]
        if goal.kind == "cyber.logs":
            params["format"] = goal.entities.get("format", "auth")
        run = self._add(
            f"Ejecutar '{check_id}' sobre {target}",
            "cyber.run_check",
            {
                "check_id": check_id,
                "target": target,
                "authorization_id": ref(auth, "id"),
                "params": params,
            },
            depends_on=[auth],
            module="cyber",
            criteria="CYBER registra la ejecución como 'completed'",
        )
        self._cyber_runs.append(run)

    def _cyber_report(self, goal: Goal) -> None:
        self._add(
            "Generar el informe de seguridad",
            "cyber.report",
            {},
            depends_on=list(self._cyber_runs),
            module="cyber",
            criteria="El informe incluye las ejecuciones de esta misión",
        )

    # --- actualización del plan -----------------------------------------------------------------
    @staticmethod
    def skip_dependents(steps: list[PlanStep], failed_id: str) -> list[str]:
        skipped: list[str] = []
        frontier = [failed_id]
        while frontier:
            current = frontier.pop()
            for step in steps:
                if current in step.depends_on and step.status is StepStatus.PENDING:
                    step.status = StepStatus.SKIPPED
                    step.error = f"No se ejecuta: falló la dependencia {current}"
                    skipped.append(step.id)
                    frontier.append(step.id)
        return skipped


def order(steps: list[PlanStep]) -> list[PlanStep]:
    """Orden topológico estable (por prioridad). Lanza :class:`PlanError` si hay ciclos."""
    by_id = {s.id: s for s in steps}
    for step in steps:
        missing = [d for d in step.depends_on if d not in by_id]
        if missing:
            raise PlanError(f"{step.id} depende de pasos inexistentes: {missing}")
    done: set[str] = set()
    result: list[PlanStep] = []
    pending = sorted(steps, key=lambda s: s.priority)
    while pending:
        ready = [s for s in pending if all(d in done for d in s.depends_on)]
        if not ready:
            raise PlanError("El plan tiene dependencias circulares")
        nxt = ready[0]
        result.append(nxt)
        done.add(nxt.id)
        pending.remove(nxt)
    return result
