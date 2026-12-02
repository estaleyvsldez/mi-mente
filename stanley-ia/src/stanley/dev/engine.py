"""DevEngine: el motor de STANLEY DEV (pipeline autónomo, reanudable y con pausas).

Etapas (``planner.STAGES``): analizar → diseñar → planificar → generar → probar → depurar →
revisar → verificar → entregar. Cada etapa guarda su resultado en la base de datos
(``dev_projects``, ``dev_tasks``, ``dev_runs``, ``dev_issues``); si el servidor se reinicia, el
proyecto queda **bloqueado («interrumpido»)** y se reanuda desde la primera etapa no terminada.

El motor **se detiene y pregunta** (estado ``blocked``) cuando:

* faltan respuestas imprescindibles (``questions``);
* hay que aprobar la especificación y la arquitectura antes de escribir código
  (``design_review``);
* regenerar sobrescribiría archivos modificados por el usuario (``conflict``);
* el COMPUTER ENGINE pide autorización humana para una acción de nivel 2/3 (``approval``);
* no hay generador para ese tipo de proyecto o stack (``no_generator``): no se finge.

Todo acceso al ordenador pasa por :class:`~stanley.dev.runner.ComputerRunner` (COMPUTER ENGINE →
SECURITY ENGINE). La persona responsable de cada acción es quien la pidió: una IA o un agente no
pueden actuar en su nombre (lo impone el COMPUTER ENGINE).
"""

from __future__ import annotations

import difflib
import hashlib
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select

from stanley.backend.db import Database
from stanley.backend.db.models import DevIssue, DevProject, DevRun, DevTask, Project
from stanley.computer import ComputerEngine
from stanley.computer.engine import ComputerError
from stanley.contracts import Report
from stanley.dev import architect, requirements
from stanley.dev.code import ProjectAnalysis, analyze_project, iter_files, rename_symbol
from stanley.dev.debugger import Debugger
from stanley.dev.git import GitError, GitManager
from stanley.dev.kinds import describe as describe_kinds
from stanley.dev.kinds import detect_kind, generator_for
from stanley.dev.memory import ProjectMemory
from stanley.dev.models import DevModels
from stanley.dev.planner import STAGES, build_plan
from stanley.dev.review import review
from stanley.dev.runner import ComputerRunner, NeedsApproval
from stanley.dev.spec import ProductSpec, slugify
from stanley.dev.testing import TestEngine, TestReport, compare
from stanley.kernel import AuditLog
from stanley.kernel.actors import is_human
from stanley.memory import MemoryEngine
from stanley.router import ModelRouter

logger = logging.getLogger("stanley.dev")
MAX_FILE_BYTES = 1_000_000
STAGE_STATUS = {
    "test": "testing",
    "verify": "testing",
    "analyze": "planning",
    "design": "planning",
    "plan": "planning",
}


class DevError(Exception):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind  # invalid | not_found | conflict | denied | busy


@dataclass
class Stop:
    """Fin de una etapa sin completarla: se espera a una persona o falló."""

    reason: str
    message: str
    status: str = "blocked"


@dataclass
class _Ctx:
    project: DevProject
    root: Path
    actor: str
    runner: ComputerRunner
    tests: TestEngine
    git: GitManager
    info: dict[str, Any] = field(default_factory=dict)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def restore_hidden(original: str, shown: str, edited: str) -> str:
    """Aplica la edición ``shown`` → ``edited`` sobre ``original`` (sin valores ocultos).

    El ocultamiento de secretos sustituye fragmentos dentro de una línea sin cambiar el número de
    líneas: las líneas que el usuario no tocó se toman del original. Si tocó una línea que tenía
    un valor oculto, no hay forma segura de saber el valor: se rechaza.
    """
    if original == shown:
        return edited
    orig, seen, new = (t.splitlines(keepends=True) for t in (original, shown, edited))
    if len(orig) != len(seen):
        raise DevError("No se puede editar este archivo desde la interfaz: contiene secretos")
    hidden = {line for o, line in zip(orig, seen, strict=True) if o != line}
    out: list[str] = []
    matcher = difflib.SequenceMatcher(a=seen, b=new, autojunk=False)
    for op, a1, a2, b1, b2 in matcher.get_opcodes():
        if op == "equal":
            out += orig[a1:a2]
            continue
        touched = [line for line in new[b1:b2] if line in hidden]
        if touched or any(line in hidden for line in seen[a1:a2] if op == "replace"):
            raise DevError(
                "Has modificado una línea con un valor oculto por seguridad (***). Edita esa "
                "línea fuera de la interfaz o elimina el secreto del código",
            )
        out += new[b1:b2]
    return "".join(out)


def _project_dict(p: DevProject) -> dict[str, Any]:
    return {
        "id": p.id,
        "project_id": p.project_id,
        "name": p.name,
        "idea": p.idea,
        "kind": p.kind,
        "origin": p.origin,
        "path": p.path,
        "stage": p.stage,
        "status": p.status,
        "blocked_reason": p.blocked_reason,
        "message": p.message,
        "stages_done": p.stages_done,
        "questions": p.questions,
        "answers": p.answers,
        "notes": p.notes,
        "owner": p.owner,
        "files": len(p.files),
        "report": p.report,
        "created_at": p.created_at.isoformat(),
        "updated_at": p.updated_at.isoformat(),
    }


class DevEngine:
    """Implementación real del contrato ``DevService`` (módulo «dev»)."""

    def __init__(
        self,
        db: Database,
        computer: ComputerEngine,
        *,
        memory: MemoryEngine | None = None,
        router: ModelRouter | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self.db = db
        self.computer = computer
        self.memory = ProjectMemory(memory)
        self.models = DevModels(router)
        self.audit = audit
        self._lock = threading.Lock()
        self._workers: dict[str, threading.Thread] = {}
        self._closing = threading.Event()

    # --- ciclo de vida --------------------------------------------------------------------------
    def boot(self) -> list[str]:
        """Proyectos que estaban en marcha al apagarse → bloqueados («interrumpido»)."""
        with self.db.transaction() as s:
            active = s.scalars(
                select(DevProject).where(DevProject.status.in_(["running", "testing", "planning"]))
            ).all()
            for p in active:
                p.status, p.blocked_reason = "blocked", "interrupted"
                p.message = f"Interrumpido en la etapa «{p.stage}»: reanúdalo cuando quieras"
            return [p.id for p in active]

    def close(self, timeout: float = 30) -> None:
        self._closing.set()
        for worker in list(self._workers.values()):
            worker.join(timeout)

    # --- consultas ------------------------------------------------------------------------------
    def list_projects(self) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(select(DevProject).order_by(DevProject.updated_at.desc())).all()
            return [_project_dict(p) for p in rows]

    def get(self, dev_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            data = _project_dict(self._load(s, dev_id))
        data["running"] = self.is_running(dev_id)
        return data

    def detail(self, dev_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            data = _project_dict(p) | {"spec": p.spec, "design": p.design}
        data["running"] = self.is_running(dev_id)
        return data

    def tasks(self, dev_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            self._load(s, dev_id)
            rows = s.scalars(select(DevTask).where(DevTask.dev_project_id == dev_id)).all()
            items = [
                {
                    "key": t.key,
                    "level": t.level,
                    "title": t.title,
                    "stage": t.stage,
                    "status": t.status,
                    "depends_on": t.depends_on,
                    "tests": t.tests,
                    "deliverables": t.deliverables,
                    "result": t.result,
                    "error": t.error,
                    "attempts": t.attempts,
                }
                for t in rows
            ]
        return sorted(items, key=lambda t: [int(x) for x in t["key"].split(".")])

    def runs(self, dev_id: str, kind: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            self._load(s, dev_id)
            query = select(DevRun).where(DevRun.dev_project_id == dev_id)
            if kind:
                query = query.where(DevRun.kind == kind)
            rows = s.scalars(query.order_by(DevRun.id.desc()).limit(limit)).all()
            return [
                {
                    "id": r.id,
                    "kind": r.kind,
                    "status": r.status,
                    "commit": r.commit,
                    "summary": r.summary,
                    "details": r.details,
                    "actor": r.actor,
                    "ts": r.ts.isoformat(),
                }
                for r in rows
            ]

    def issues(self, dev_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            self._load(s, dev_id)
            rows = s.scalars(
                select(DevIssue).where(DevIssue.dev_project_id == dev_id).order_by(DevIssue.id)
            ).all()
            return [
                {
                    "id": i.id,
                    "run_id": i.run_id,
                    "test": i.test_id,
                    "category": i.category,
                    "exception": i.exception,
                    "file": i.file,
                    "line": i.line,
                    "root_cause": i.root_cause,
                    "status": i.status,
                    "fix": i.fix,
                    "commit": i.commit,
                    "ts": i.ts.isoformat(),
                }
                for i in rows
            ]

    def capabilities(self) -> dict[str, Any]:
        return {
            "kinds": describe_kinds(),
            "models": self.models.status(),
            "memory": self.memory.available,
        }

    def is_running(self, dev_id: str) -> bool:
        worker = self._workers.get(dev_id)
        return worker is not None and worker.is_alive()

    # --- creación -------------------------------------------------------------------------------
    def create(
        self,
        idea: str,
        *,
        actor: str,
        name: str | None = None,
        answers: dict[str, str] | None = None,
        confirm_design: bool = True,
    ) -> dict[str, Any]:
        """Registra el proyecto (etapa «analyze», pendiente). :meth:`start` lo pone en marcha."""
        self._human(actor)
        idea = idea.strip()
        if len(idea) < 10:
            raise DevError("Describe la idea con al menos 10 caracteres")
        kind = detect_kind(idea)
        if name:
            title = name.strip()[:200]
        elif kind.id == "web_app":
            title = requirements.analyze_rules(idea, answers or {}).name
        else:  # sin generador: el analizador de apps web no sabe nombrarlo
            title = f"{kind.title}: {' '.join(idea.split()[:8])}"[:200]
        slug = self._free_slug(slugify(title, "-")[:40] or "proyecto")
        root = self.computer.workspace / "dev" / slug
        report = {"approvals": [], "confirm_design": confirm_design}
        return self._insert(title, idea, kind.id, "generated", root, actor, answers or {}, report)

    def import_project(self, path: str, *, actor: str, name: str | None = None) -> dict[str, Any]:
        """Proyecto existente (dentro de las raíces autorizadas del COMPUTER ENGINE)."""
        self._human(actor)
        root = self.computer.files.resolve(path)
        if not root.is_dir():
            raise DevError(f"No es una carpeta: {root}", "not_found")
        with self.db.transaction() as s:
            if s.scalars(select(DevProject).where(DevProject.path == str(root))).first():
                raise DevError("Ese proyecto ya está registrado", "conflict")
        analysis = analyze_project(root)
        title = (name or root.name)[:200]
        report = {"approvals": [], "analysis": analysis.as_dict() | {"files": len(analysis.files)}}
        created = self._insert(
            title,
            "",
            "existing",
            "imported",
            root,
            actor,
            {},
            report,
            stage="deliver",
            status="completed",
            done=list(STAGES),
        )
        self.memory.remember(
            created["project_id"],
            "estructura",
            f"Estructura de {title}",
            f"Lenguajes: {analysis.languages}. Dependencias: {analysis.dependencies}. "
            f"Archivos: {len(analysis.files)}",
        )
        return created

    def _insert(
        self,
        title: str,
        idea: str,
        kind: str,
        origin: str,
        root: Path,
        actor: str,
        answers: dict[str, str],
        report: dict[str, Any],
        *,
        stage: str = "analyze",
        status: str = "pending",
        done: list[str] | None = None,
    ) -> dict[str, Any]:
        with self.db.transaction() as s:
            slug = self._free_slug(f"dev-{slugify(title, '-')[:40] or 'proyecto'}", s)
            backend = Project(slug=slug, name=title, description=(idea or str(root))[:2000])
            s.add(backend)
            s.flush()
            p = DevProject(
                project_id=backend.id,
                name=title,
                idea=idea,
                kind=kind,
                origin=origin,
                path=str(root),
                stage=stage,
                status=status,
                stages_done=done or [],
                answers=answers,
                report=report,
                owner=actor,
                message="",
            )
            s.add(p)
            s.flush()
            data = _project_dict(p)
        self._audit("dev.project.create", actor, {"id": data["id"], "origin": origin})
        return data

    def _free_slug(self, base: str, session: Any = None) -> str:
        def taken(slug: str, s: Any) -> bool:
            return (
                s.scalars(select(Project).where(Project.slug == slug)).first() is not None
                or s.scalars(select(DevProject).where(DevProject.path.like(f"%/{slug}"))).first()
                is not None
            )

        def search(s: Any) -> str:
            candidate, n = base, 1
            while taken(candidate, s):
                n += 1
                candidate = f"{base}-{n}"
            return candidate

        if session is not None:
            return search(session)
        with self.db.transaction() as s:
            return search(s)

    # --- decisiones de la persona ---------------------------------------------------------------
    def answer(self, dev_id: str, answers: dict[str, str], *, actor: str) -> dict[str, Any]:
        """Respuestas a las preguntas; el análisis se rehace desde el principio."""
        self._human(actor)
        self._idle(dev_id)
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            self._owner(p, actor)
            if p.origin != "generated":
                raise DevError("Las preguntas solo existen en proyectos generados")
            p.answers = {**p.answers, **{k: str(v)[:2000] for k, v in answers.items()}}
            p.stages_done = []
            p.stage, p.status, p.blocked_reason, p.message = "analyze", "pending", "", ""
            p.report = {**p.report, "approvals": []}
        return self.get(dev_id)

    def approve(self, dev_id: str, decision: str, *, actor: str) -> dict[str, Any]:
        """``design`` (especificación y arquitectura) u ``overwrite`` (archivos del usuario)."""
        self._human(actor)
        if decision not in ("design", "overwrite"):
            raise DevError("Decisión desconocida: usa «design» u «overwrite»")
        self._idle(dev_id)
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            self._owner(p, actor)
            p.report = {**p.report, "approvals": sorted({*p.report.get("approvals", []), decision})}
            p.status, p.blocked_reason, p.message = "pending", "", ""
        self._audit("dev.approve", actor, {"id": dev_id, "decision": decision})
        return self.get(dev_id)

    # --- ejecución del pipeline -----------------------------------------------------------------
    def start(self, dev_id: str, *, actor: str) -> dict[str, Any]:
        """Avanza en segundo plano desde la primera etapa sin terminar (también para reanudar)."""
        self._prepare_run(dev_id, actor)
        worker = threading.Thread(
            target=self._advance_safe, args=(dev_id, actor), name=f"dev-{dev_id[:8]}", daemon=True
        )
        with self._lock:
            self._workers[dev_id] = worker
        worker.start()
        return self.get(dev_id)

    def run(self, dev_id: str, *, actor: str) -> dict[str, Any]:
        """Lo mismo que :meth:`start`, pero esperando el resultado (CLI y pruebas)."""
        self._prepare_run(dev_id, actor)
        with self._lock:
            self._workers[dev_id] = threading.current_thread()
        try:
            self._advance_safe(dev_id, actor)
        finally:
            with self._lock:
                self._workers.pop(dev_id, None)
        return self.get(dev_id)

    def _prepare_run(self, dev_id: str, actor: str) -> None:
        self._human(actor)
        self._idle(dev_id)
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            self._owner(p, actor)
            if p.status == "completed" and p.origin == "generated":
                raise DevError("El proyecto ya está terminado", "conflict")
            if p.status == "blocked" and p.blocked_reason in (
                "questions",
                "design_review",
                "conflict",
                "no_generator",
            ):
                raise DevError(f"Esperando una decisión: {p.message}", "conflict")
            p.status, p.blocked_reason, p.message = "running", "", ""

    def _advance_safe(self, dev_id: str, actor: str) -> None:
        try:
            self._advance(dev_id, actor)
        except Exception as exc:  # el hilo nunca muere en silencio: queda registrado
            logger.exception("STANLEY DEV: fallo inesperado en %s", dev_id)
            self._finish_stage(dev_id, None, Stop("error", f"Error interno: {exc}", "failed"))

    def _advance(self, dev_id: str, actor: str) -> None:
        stages: dict[str, Callable[[_Ctx], Stop | str]] = {
            "analyze": self._stage_analyze,
            "design": self._stage_design,
            "plan": self._stage_plan,
            "generate": self._stage_generate,
            "test": self._stage_test,
            "debug": self._stage_debug,
            "review": self._stage_review,
            "verify": self._stage_verify,
            "deliver": self._stage_deliver,
        }
        while not self._closing.is_set():
            ctx = self._context(dev_id, actor)
            pending = [st for st in STAGES if st not in ctx.project.stages_done]
            if not pending:
                self._finish_stage(dev_id, None, None)
                return
            stage = pending[0]
            self._enter_stage(dev_id, stage)
            try:
                outcome = stages[stage](ctx)
            except NeedsApproval as exc:
                outcome = Stop(
                    "approval",
                    f"El ordenador espera tu autorización (tarea "
                    f"{exc.task_id}) en /ordenador; después reanuda el proyecto",
                )
            except (GitError, RuntimeError, ValueError, OSError) as exc:
                outcome = Stop("error", f"La etapa «{stage}» falló: {exc}", "failed")
            self._finish_stage(dev_id, stage, outcome)
            if isinstance(outcome, Stop):
                return
        self._finish_stage(dev_id, None, Stop("interrupted", "Servidor detenido"))

    def _context(self, dev_id: str, actor: str) -> _Ctx:
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            s.expunge(p)
        runner = ComputerRunner(self.computer, actor)
        tests = TestEngine(runner)
        return _Ctx(p, Path(p.path), actor, runner, tests, GitManager(runner))

    def _enter_stage(self, dev_id: str, stage: str) -> None:
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            p.stage, p.status = stage, STAGE_STATUS.get(stage, "running")
            for t in s.scalars(
                select(DevTask).where(DevTask.dev_project_id == dev_id, DevTask.stage == stage)
            ):
                t.status, t.attempts = "running", t.attempts + 1

    def _finish_stage(self, dev_id: str, stage: str | None, outcome: Stop | str | None) -> None:
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            if isinstance(outcome, Stop):
                p.status, p.blocked_reason, p.message = (
                    outcome.status,
                    outcome.reason,
                    (outcome.message[:4000]),
                )
                task_status = "failed" if outcome.status == "failed" else "blocked"
            else:
                if stage is not None:
                    p.stages_done = [*p.stages_done, stage]
                    p.status, p.message = "running", outcome or ""
                else:
                    p.status, p.blocked_reason, p.message = "completed", "", "Proyecto entregado"
                task_status = "completed"
            if stage is not None:
                for t in s.scalars(
                    select(DevTask).where(DevTask.dev_project_id == dev_id, DevTask.stage == stage)
                ):
                    t.status = task_status
                    if isinstance(outcome, Stop):
                        t.error = outcome.message[:2000]
                    else:
                        t.result = (outcome or "")[:2000]

    # --- etapas ---------------------------------------------------------------------------------
    def _stage_analyze(self, ctx: _Ctx) -> Stop | str:
        p = ctx.project
        kind = detect_kind(p.idea)
        if kind.id != "web_app":
            return Stop(
                "no_generator",
                f"«{kind.title}» todavía no tiene generador en STANLEY "
                f"DEV. Tecnologías recomendadas: {kind.technologies}. Necesitaría: "
                f"{kind.needs}. No se genera nada que no se pueda verificar.",
            )
        ask = self.models.ask_spec if self.models.status()["requisitos"]["available"] else None
        spec, notes = requirements.analyze(p.idea, p.answers, ask_model=ask)
        spec = spec.model_copy(update={"answers": {**spec.answers, **p.answers}})
        questions = [q.model_dump() | {"answer": spec.answers.get(q.id)} for q in spec.questions]
        self._save(p.id, spec=spec.model_dump(), notes=notes, questions=questions)
        blocking = spec.blocking_questions()
        if blocking:
            return Stop(
                "questions", "Necesito tu respuesta: " + " · ".join(q.text for q in blocking)
            )
        self.memory.remember(
            p.project_id,
            "requisitos",
            f"Requisitos de {spec.name}",
            f"Idea: {p.idea}\nRoles: {[r.name for r in spec.roles]}\n"
            f"Entidades: {[e.name for e in spec.entities]}\n"
            f"Respuestas: {spec.answers}",
        )
        return f"{len(spec.entities)} entidades, {len(spec.roles)} roles"

    def _stage_design(self, ctx: _Ctx) -> Stop | str:
        spec = ProductSpec.model_validate(ctx.project.spec)
        d = architect.design(spec)
        self._save(ctx.project.id, design=d.as_dict())
        chosen = d.stack.get("chosen")
        if generator_for(chosen) is None:
            return Stop(
                "no_generator",
                "Ningún stack con generador tiene las herramientas "
                f"necesarias instaladas: {d.stack.get('evaluated')}",
            )
        pid = ctx.project.project_id
        self.memory.remember(
            pid,
            "arquitectura",
            f"Arquitectura de {spec.name}",
            f"Stack: {chosen}. Módulos: {[m['name'] for m in d.modules]}. "
            f"Patrones: {[x['pattern'] for x in d.patterns]}",
        )
        for decision in d.decisions[:5]:
            self.memory.remember(
                pid, "decision", decision.get("title", "Decisión")[:200], str(decision)[:2000]
            )
        return f"Stack «{chosen}»" + (f" — {d.stack['gap']}" if d.stack.get("gap") else "")

    def _stage_plan(self, ctx: _Ctx) -> Stop | str:
        p = ctx.project
        spec = ProductSpec.model_validate(p.spec)
        nodes = build_plan(spec, architect.design(spec))
        with self.db.transaction() as s:
            s.execute(delete(DevTask).where(DevTask.dev_project_id == p.id))
            for n in nodes:
                done = n.stage in ("analyze", "design", "plan")
                s.add(
                    DevTask(
                        dev_project_id=p.id,
                        key=n.key,
                        level=n.level,
                        title=n.title[:300],
                        stage=n.stage,
                        status="completed" if done else "pending",
                        depends_on=n.depends_on,
                        tests=n.tests,
                        deliverables=n.deliverables,
                    )
                )
        if p.report.get("confirm_design", True) and "design" not in p.report.get("approvals", []):
            return Stop(
                "design_review",
                "Revisa la especificación, los supuestos y la "
                "arquitectura; apruébalos para empezar a escribir código",
            )
        return f"{len(nodes)} nodos en el plan"

    def _stage_generate(self, ctx: _Ctx) -> Stop | str:
        p = ctx.project
        spec = ProductSpec.model_validate(p.spec)
        d = architect.design(spec)
        generator = generator_for(d.stack.get("chosen"))
        if generator is None:
            return Stop("no_generator", "No hay generador para el stack elegido")
        files = generator(spec, d)
        touched = self._user_modified(ctx.root, p.files, files)
        if touched and "overwrite" not in p.report.get("approvals", []):
            return Stop(
                "conflict",
                "Regenerar sobrescribiría archivos que has modificado: "
                + ", ".join(touched[:20])
                + ". Autoriza «overwrite» (se guarda antes "
                "un checkpoint Git para poder recuperarlos) o deja el proyecto así",
            )
        if not ctx.root.exists():
            ctx.runner.mkdir(ctx.root)
        if ctx.git.is_repo(ctx.root):
            ctx.git.checkpoint(ctx.root, "respaldo antes de generar")
        ctx.runner.write_files(ctx.root, files, reason=f"generar {spec.name}")
        commit = ctx.git.checkpoint(ctx.root, f"generación de {spec.name}")
        self._save(p.id, files={rel: _sha(c) for rel, c in files.items()})
        self._drop_approval(p.id, "overwrite")
        self.memory.remember(
            p.project_id, "estructura", f"Archivos de {spec.name}", "\n".join(sorted(files))[:8000]
        )
        return f"{len(files)} archivos; commit {(commit or '')[:8]}"

    @staticmethod
    def _user_modified(root: Path, known: dict[str, str], new: dict[str, str]) -> list[str]:
        changed = []
        for rel in sorted(new):
            path = root / rel
            if not path.is_file():
                continue
            current = _sha(path.read_text("utf-8", errors="replace"))
            if known.get(rel) != current:  # no lo escribió STANLEY o alguien lo cambió después
                changed.append(rel)
        return changed

    def _stage_test(self, ctx: _Ctx) -> Stop | str:
        report = self._test(ctx, "test")
        return self._describe(report)

    def _stage_debug(self, ctx: _Ctx) -> Stop | str:
        last = self.runs(ctx.project.id, "test", limit=1)
        if last and last[0]["status"] == "passed":
            return "Sin errores que depurar"
        report = ctx.tests.run(ctx.root, analyze_project(ctx.root))
        final = self._debug(ctx, report)
        if not final.ok:
            pending = ", ".join(t.id for t in final.failing[:5]) or "comprobaciones"
            return Stop(
                "tests_failing",
                f"Siguen fallando: {pending}. Revisa los errores "
                "detectados (las correcciones sin verificar no se aplican)",
                "failed",
            )
        return self._describe(final)

    def _stage_review(self, ctx: _Ctx) -> Stop | str:
        result = review(ctx.root)
        data = result.as_dict()
        self._record_run(
            ctx,
            "review",
            "passed",
            {"score": data["score"], "findings": len(result.findings)},
            data,
        )
        return f"Puntuación {data['score']}/100, {len(result.findings)} observaciones"

    def _stage_verify(self, ctx: _Ctx) -> Stop | str:
        started = ctx.runner.start_server(
            ctx.root,
            [
                "python",
                "servidor.py",
                "--port",
                "{port}",
                "--db",  # BD propia de la verificación: el proyecto entregado queda sin datos
                ".stanley-build/verificacion.db",
            ],
            name=f"dev-{ctx.root.name}",
            health_path="/api/meta",
        )
        port, process_id = int(started["port"]), str(started["process_id"])
        try:
            checks = {
                path: ctx.runner.http(ctx.root, port, "GET", path).get("status")
                for path in ("/", "/api/meta", "/app.js")
            }
        finally:
            ctx.runner.stop_server(ctx.root, process_id)
        ok = all(status == 200 for status in checks.values())
        self._record_run(ctx, "verify", "passed" if ok else "failed", {"http": checks}, {})
        if not ok:
            return Stop(
                "verify_failed", f"La aplicación arrancó pero respondió: {checks}", "failed"
            )
        return f"La aplicación arranca y responde: {checks}"

    def _stage_deliver(self, ctx: _Ctx) -> Stop | str:
        p = ctx.project
        tests = self.runs(p.id, "test", limit=1)
        reviews = self.runs(p.id, "review", limit=1)
        commit = ctx.git.checkpoint(ctx.root, "entrega") or ctx.git.head(ctx.root)
        summary = {
            "commit": commit,
            "tests": tests[0]["summary"] if tests else None,
            "review": reviews[0]["summary"] if reviews else None,
            "issues": len(self.issues(p.id)),
            "run": "python servidor.py --port 8080",
            "admin": "python servidor.py --crear-admin correo@ejemplo.com",
        }
        self._save(p.id, report={**p.report, "delivery": summary})
        t: dict[str, Any] = tests[0]["summary"] if tests else {}
        r: dict[str, Any] = reviews[0]["summary"] if reviews else {}
        self.memory.remember(
            p.project_id,
            "progreso",
            f"Entrega de {p.name}",
            f"Entregado en el commit {commit or '(sin commit)'}. Pruebas: "
            f"{t.get('tests', 0) - t.get('failing', 0)}/{t.get('tests', 0)} correctas. "
            f"Revisión: {r.get('score', '-')}/100. Errores registrados: {summary['issues']}.",
        )
        return "Entregado"

    # --- pruebas y depuración (también como operaciones sueltas) --------------------------------
    def _test(self, ctx: _Ctx, kind: str) -> TestReport:
        report = ctx.tests.run(ctx.root, analyze_project(ctx.root))
        previous = self.runs(ctx.project.id, "test", limit=1)
        diff = compare(previous[0]["details"].get("tests", []) if previous else [], report.tests)
        commit = self._head(ctx)
        self._record_run(
            ctx,
            kind,
            "passed" if report.ok else "failed",
            report.summary() | {"regressions": diff["regressions"], "fixed": diff["fixed"]},
            report.as_dict(),
            commit=commit,
        )
        return report

    def _debug(self, ctx: _Ctx, report: TestReport) -> TestReport:
        fixer = self.models.fix_file if self.models.status()["depuracion"]["available"] else None
        result = Debugger(ctx.runner, ctx.tests, ctx.git, model_fix=fixer).fix(ctx.root, report)
        final = result.final or report
        run_id = self._record_run(
            ctx,
            "debug",
            "passed" if final.ok else "failed",
            final.summary() | {"rounds": result.rounds},
            result.as_dict(),
            commit=self._head(ctx),
        )
        with self.db.transaction() as s:
            for i in result.issues:
                s.add(
                    DevIssue(
                        dev_project_id=ctx.project.id,
                        run_id=run_id,
                        test_id=i.test[:300],
                        category=i.category[:40],
                        exception=i.exception[:100],
                        file=i.file or "",
                        line=i.line,
                        root_cause=i.root_cause,
                        status=i.status,
                        fix=i.fix,
                        commit=self._head(ctx),
                    )
                )
        for i in result.issues:
            self.memory.remember(
                ctx.project.project_id,
                "solucion" if i.status == "fixed" else "problema",
                f"{i.exception or i.category} en {i.file}:{i.line}",
                f"Causa: {i.root_cause}\nEstado: {i.status}\nCorrección: {i.fix}",
            )
        self._record_run(
            ctx,
            "test",
            "passed" if final.ok else "failed",
            final.summary() | {"regressions": [], "fixed": []},
            final.as_dict(),
            commit=self._head(ctx),
        )
        return final

    @staticmethod
    def _describe(report: TestReport) -> str:
        s = report.summary()
        checks = s["checks"]
        passed = sum(1 for status in checks.values() if status == "passed")
        return (
            f"Pruebas: {s['tests'] - s['failing']}/{s['tests']} correctas; comprobaciones: "
            f"{passed}/{len(checks)}"
        )

    def _head(self, ctx: _Ctx) -> str:
        try:
            return ctx.git.head(ctx.root) if ctx.git.is_repo(ctx.root) else ""
        except GitError:
            return ""

    # --- operaciones sobre un proyecto (API e interfaz) -----------------------------------------
    def operate(self, dev_id: str, *, actor: str) -> _Ctx:
        """Contexto para operar: persona dueña, proyecto quieto y memoria recuperada."""
        self._human(actor)
        self._idle(dev_id)
        ctx = self._context(dev_id, actor)
        self._owner(ctx.project, actor)
        ctx.info["memory"] = self.memory.recall(ctx.project.project_id)
        return ctx

    def test_project(self, dev_id: str, *, actor: str) -> dict[str, Any]:
        ctx = self.operate(dev_id, actor=actor)
        return self._test(ctx, "test").as_dict()

    def debug_project(self, dev_id: str, *, actor: str) -> dict[str, Any]:
        ctx = self.operate(dev_id, actor=actor)
        report = self._test(ctx, "test")
        if report.ok:
            return {"fixed": [], "final": report.summary(), "note": "No hay errores"}
        final = self._debug(ctx, report)
        return {"final": final.summary(), "issues": self.issues(dev_id)}

    def review_project(self, dev_id: str, *, actor: str) -> dict[str, Any]:
        ctx = self.operate(dev_id, actor=actor)
        result = review(ctx.root)
        data = result.as_dict()
        self._record_run(
            ctx,
            "review",
            "passed",
            {"score": data["score"], "findings": len(result.findings)},
            data,
        )
        return data

    def files(self, dev_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            root = Path(self._load(s, dev_id).path)
        if not root.is_dir():
            return []
        return [
            {"path": f.relative_to(root).as_posix(), "size": f.stat().st_size}
            for f in iter_files(root)
        ]

    def read_file(self, dev_id: str, rel: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            root = Path(self._load(s, dev_id).path)
        path = self._inside(root, rel)
        if not path.is_file():
            raise DevError(f"No existe: {rel}", "not_found")
        if path.stat().st_size > MAX_FILE_BYTES:
            raise DevError("Archivo demasiado grande para el editor")
        try:
            raw = path.read_text("utf-8")
        except UnicodeDecodeError as exc:
            raise DevError("Archivo binario: no se puede editar como texto") from exc
        shown = self._redact(raw)
        # Las respuestas nunca llevan secretos (SECURITY ENGINE): se avisa de lo ocultado y se da la
        # huella del original para detectar al guardar si alguien lo cambió entretanto.
        return {"path": rel, "content": shown, "redacted": shown != raw, "sha256": _sha(raw)}

    def write_file(
        self, dev_id: str, rel: str, content: str, *, actor: str, base_sha256: str | None = None
    ) -> dict[str, Any]:
        """Edición manual: checkpoint antes, escritura vía COMPUTER ENGINE, checkpoint después.

        Las líneas que el editor recibió con valores ocultos (``***``) se reconstruyen desde el
        original; si se modificó una de ellas, se rechaza (no se puede escribir un secreto ciego).
        """
        ctx = self.operate(dev_id, actor=actor)
        path = self._inside(ctx.root, rel)
        if len(content.encode("utf-8")) > MAX_FILE_BYTES:
            raise DevError("Contenido demasiado grande")
        if path.is_file():
            current = path.read_text("utf-8", errors="replace")
            if base_sha256 and _sha(current) != base_sha256:
                raise DevError(
                    f"{rel} cambió desde que lo abriste: vuelve a abrirlo para no perder esos "
                    "cambios",
                    "conflict",
                )
            content = restore_hidden(current, self._redact(current), content)
        ctx.git.checkpoint(ctx.root, f"antes de editar {rel}")
        ctx.runner.write_files(ctx.root, {rel: content}, reason=f"editar {rel}")
        commit = ctx.git.checkpoint(ctx.root, f"edición de {rel} por {actor}")
        return {
            "path": rel,
            "commit": commit,
            "memory_context": len(ctx.info["memory"].get("memories", [])),
        }

    def rename(self, dev_id: str, old: str, new: str, *, actor: str) -> dict[str, Any]:
        """Refactorización: renombra un símbolo de Python y verifica con las pruebas."""
        ctx = self.operate(dev_id, actor=actor)
        changes = rename_symbol(ctx.root, old, new)
        if not changes:
            raise DevError(f"No se encontró «{old}»", "not_found")
        before = self._test(ctx, "test")
        ctx.git.checkpoint(ctx.root, f"antes de renombrar {old}")
        ctx.runner.write_files(ctx.root, changes, reason=f"renombrar {old} → {new}")
        after = ctx.tests.run(ctx.root, analyze_project(ctx.root))
        regressions = compare([t.as_dict() for t in before.tests], after.tests)["regressions"]
        if regressions or (before.ok and not after.ok):
            originals = {rel: ctx.git.show_file(ctx.root, "HEAD", rel) for rel in changes}
            ctx.runner.write_files(ctx.root, originals, reason="revertir renombrado")
            return {
                "applied": False,
                "regressions": regressions or ["comprobaciones"],
                "files": sorted(changes),
            }
        commit = ctx.git.checkpoint(ctx.root, f"renombrar {old} → {new}")
        return {
            "applied": True,
            "files": sorted(changes),
            "commit": commit,
            "tests": after.summary(),
        }

    def _reader(self, dev_id: str, actor: str) -> _Ctx:
        """Contexto de solo lectura (historial): no exige ser el dueño ni que esté parado."""
        self._human(actor)
        return self._context(dev_id, actor)

    def git_log(self, dev_id: str, *, actor: str) -> list[dict[str, str]]:
        ctx = self._reader(dev_id, actor)
        if not ctx.git.is_repo(ctx.root):
            return []
        return [c.as_dict() for c in ctx.git.log(ctx.root)]

    def git_diff(self, dev_id: str, commit: str, *, actor: str) -> str:
        ctx = self._reader(dev_id, actor)
        return ctx.git.diff(ctx.root, f"{commit}~1", commit)

    def restore(self, dev_id: str, commit: str, paths: list[str], *, actor: str) -> dict[str, Any]:
        ctx = self.operate(dev_id, actor=actor)
        for rel in paths:
            self._inside(ctx.root, rel)
        return ctx.git.restore(ctx.root, commit, paths)

    def terminal(self, dev_id: str, command: list[str], *, actor: str) -> dict[str, Any]:
        """Orden en la carpeta del proyecto, con la política del COMPUTER ENGINE (sin shell)."""
        ctx = self.operate(dev_id, actor=actor)
        try:
            result = ctx.runner.run(
                ctx.root, command, title=" ".join(command)[:200], keep_output=50_000
            )
        except NeedsApproval as exc:  # nivel 2/3: una persona decide en /ordenador
            return {
                "command": command,
                "status": "waiting_approval",
                "task_id": exc.task_id,
                "approvals": exc.approvals,
                "exit_code": None,
                "output": "",
                "error": "Esta orden necesita tu autorización en /ordenador antes de ejecutarse",
            }
        except ComputerError as exc:  # rechazada por la política de seguridad
            raise DevError(str(exc), "denied") from exc
        return {
            "command": command,
            "exit_code": result.exit_code,
            "status": result.status,
            "output": result.output,
            "error": result.error,
            "task_id": result.task_id,
        }

    def memory_context(self, dev_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            pid = self._load(s, dev_id).project_id
        return self.memory.recall(pid)

    # --- contratos DevService y DevProjects -------------------------------------------------
    def analyze(self, path: str) -> Report:
        root = self.computer.files.resolve(path)
        analysis: ProjectAnalysis = analyze_project(root)
        data = analysis.as_dict()
        return Report(
            title=f"Análisis de {root.name}",
            summary=f"{len(analysis.files)} archivos; lenguajes: {', '.join(analysis.languages)}",
            data=data,
        )

    def request_project(self, idea: str, actor: str) -> Report:
        """Desde CORE: crea el proyecto y lo pone en marcha (se detiene a revisar el diseño)."""
        created = self.create(idea, actor=actor)
        started = self.start(created["id"], actor=actor)
        return Report(
            title=f"Proyecto «{created['name']}»",
            summary=f"Proyecto «{created['name']}» creado en STANLEY DEV",
            data={k: started[k] for k in ("id", "name", "status", "blocked_reason", "path")},
        )

    def run_tests(self, path: str) -> Report:
        root = self.computer.files.resolve(path)
        with self.db.transaction() as s:
            p = s.scalars(select(DevProject).where(DevProject.path == str(root))).first()
            found = (p.id, p.owner) if p is not None else None
        if found is None:
            return Report(
                title="Pruebas no ejecutadas",
                summary="Ese proyecto no está "
                "registrado en STANLEY DEV: impórtalo para tener una persona "
                "responsable de las ejecuciones",
                data={"path": str(root)},
            )
        report = self.test_project(found[0], actor=found[1])
        return Report(
            title=f"Pruebas de {root.name}",
            summary=(
                "Todo correcto"
                if not report["summary"]["failing"]
                else f"{report['summary']['failing']} pruebas fallan"
            ),
            data=report,
        )

    # --- utilidades -----------------------------------------------------------------------------
    def _load(self, s: Any, dev_id: str) -> DevProject:
        p = s.get(DevProject, dev_id)
        if p is None:
            raise DevError(f"Proyecto de desarrollo no encontrado: {dev_id}", "not_found")
        return p  # type: ignore[no-any-return]

    def _save(self, dev_id: str, **values: Any) -> None:
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            for key, value in values.items():
                setattr(p, key, value)

    def _drop_approval(self, dev_id: str, decision: str) -> None:
        with self.db.transaction() as s:
            p = self._load(s, dev_id)
            approvals = [a for a in p.report.get("approvals", []) if a != decision]
            p.report = {**p.report, "approvals": approvals}

    def _record_run(
        self,
        ctx: _Ctx,
        kind: str,
        status: str,
        summary: dict[str, Any],
        details: dict[str, Any],
        commit: str = "",
    ) -> int:
        with self.db.transaction() as s:
            run = DevRun(
                dev_project_id=ctx.project.id,
                kind=kind,
                status=status,
                commit=commit,
                summary=summary,
                details=details,
                actor=ctx.actor,
            )
            s.add(run)
            s.flush()
            return int(run.id)

    def _idle(self, dev_id: str) -> None:
        if self.is_running(dev_id):
            raise DevError("El proyecto está trabajando ahora; espera a que termine", "busy")

    @staticmethod
    def _human(actor: str) -> None:
        if not is_human(actor):
            raise DevError(
                "Solo una persona puede dirigir STANLEY DEV (una IA o un agente no "
                "pueden actuar en su nombre)",
                "denied",
            )

    @staticmethod
    def _owner(p: DevProject, actor: str) -> None:
        if p.owner != actor:
            raise DevError("Este proyecto pertenece a otra persona", "denied")

    @staticmethod
    def _inside(root: Path, rel: str) -> Path:
        path = (root / rel).resolve()
        if not path.is_relative_to(root.resolve()) or ".git" in Path(rel).parts:
            raise DevError(f"Ruta fuera del proyecto: {rel}", "denied")
        return path

    def _redact(self, text: str) -> str:
        return self.computer.security.secrets.redact(text)

    def _audit(self, event: str, actor: str, data: dict[str, Any]) -> None:
        if self.audit is not None:
            self.audit.append(event, actor, data)
