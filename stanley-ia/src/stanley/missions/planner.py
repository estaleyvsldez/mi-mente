"""Planificador: convierte un objetivo en lenguaje natural en un plan estructurado.

1. **Análisis:** resultado esperado, complejidad, riesgos (con su nivel de autorización) y
   recursos estimados (tareas, tareas con modelo, tokens, herramientas, agentes, paralelismo).
2. **Plantillas** por tipo de misión (auditoría de código, análisis de datos y trading,
   desarrollo de software, contenido para redes, investigación, misión sencilla). Cada tarea
   tiene objetivo concreto, agente responsable, dependencias, criterios de aceptación, prioridad y
   resultado esperado. Las tareas sin dependencias entre sí se ejecutan en paralelo.
3. **Planificación con modelo (opcional):** si el Model Router tiene un modelo disponible y el
   objetivo no encaja en ninguna plantilla, se le pide un plan JSON que se **valida** (agentes y
   acciones de la lista cerrada, dependencias, número de tareas). Si no hay modelo o la
   respuesta no es válida, se usa un plan genérico.

Las acciones de nivel 3 sin herramienta (publicar, enviar, dinero, trading real) nunca se
planifican como ejecutables: se registran como riesgo y como tarea bloqueada que lo explica.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stanley.memory.embeddings import normalize
from stanley.missions.agents import AGENTS
from stanley.missions.models import MissionCreate, TaskSpec
from stanley.missions.tools import TOOLS

MODEL = "model.complete"
REPORT = "report.compose"
REVIEW = "review.verify"
SPECIAL_ACTIONS = {MODEL, REPORT, REVIEW, "external.blocked"}

RISK_RULES: tuple[tuple[str, int, str, str], ...] = (
    ("delete", 3, r"\b(borra|elimina|suprime|destruye)\b", "eliminar información"),
    (
        "publish",
        3,
        r"\b(publica|sube (el|un|los)? ?\w* ?a (youtube|tiktok|facebook|instagram))\b",
        "publicar contenido",
    ),
    (
        "message",
        3,
        r"\b(envia|manda) (un |una |el |la )?(correo|email|mensaje|sms|tuit)\b",
        "enviar mensajes",
    ),
    (
        "money",
        3,
        r"\b(compra|vende|transfiere|paga|invierte|opera en real|trading real|"
        r"orden de (compra|venta))\b",
        "operación financiera o trading real",
    ),
    (
        "install",
        2,
        r"\b(instala|anade la dependencia|pip install|npm install)\b",
        "instalar dependencias",
    ),
    ("config", 2, r"\b(cambia|modifica) (la )?configuracion\b", "cambiar configuraciones"),
)
TEMPLATES: list[tuple[str, str]] = [
    (
        "code_audit",
        r"\b(revisa|analiza|audita|inspecciona|comprueba)\b.*\b(codigo|proyecto|"
        r"repositorio|carpeta|programa|seguridad)\b",
    ),
    (
        "data_trading",
        r"\b(datos|precios|csv|backtest|estrategia|cotizacion|mercado|trading|"
        r"estadistic)\w*",
    ),
    (
        "software",
        r"\b(desarrolla|construye|crea|programa|implementa)\b.*\b(aplicacion|app|"
        r"programa|api|web|sistema|servicio|herramienta)\b",
    ),
    (
        "media",
        r"\b(youtube|tiktok|facebook|instagram|contenido|canal|guion|redes sociales|"
        r"monetiz)\w*",
    ),
    ("research", r"\b(investiga|compara|busca|resume|documenta|averigua|recopila)\w*"),
]


@dataclass
class Plan:
    name: str
    objective: str
    expected_result: str
    complexity: str
    template: str
    tasks: list[TaskSpec]
    risks: list[dict[str, Any]]
    resources: dict[str, Any]
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "objective": self.objective,
            "expected_result": self.expected_result,
            "complexity": self.complexity,
            "template": self.template,
            "risks": self.risks,
            "resources": self.resources,
            "notes": self.notes,
            "tasks": [t.model_dump() for t in self.tasks],
        }


class _Builder:
    def __init__(self) -> None:
        self.tasks: list[TaskSpec] = []

    def add(
        self,
        title: str,
        objective: str,
        agent: str,
        action: str,
        *,
        params: dict[str, Any] | None = None,
        deps: list[str] | None = None,
        acceptance: list[dict[str, Any]] | None = None,
        expected: str = "",
        required: bool = True,
        priority: int = 3,
    ) -> str:
        key = f"t{len(self.tasks) + 1}"
        self.tasks.append(
            TaskSpec(
                key=key,
                title=title,
                objective=objective,
                agent=agent,
                action=action,
                params=params or {},
                depends_on=deps or [],
                acceptance=acceptance or [{"type": "output_nonempty"}],
                expected_result=expected,
                required=required,
                priority=priority,
            )
        )
        return key


def _risks(text: str) -> list[dict[str, Any]]:
    found = []
    for kind, level, pattern, label in RISK_RULES:
        if re.search(pattern, text):
            found.append(
                {
                    "kind": kind,
                    "level": level,
                    "label": label,
                    "handling": "se pedirá autorización explícita"
                    if kind == "delete"
                    else "no hay herramienta autorizada: no se ejecutará"
                    if level == 3
                    else "no hay herramienta para ello: no se ejecutará",
                }
            )
    return found


def _has_tests(path: str) -> bool:
    base = Path(path)
    if not base.is_dir():
        return False
    return any(True for _ in zip(range(1), base.rglob("test_*.py"), strict=False))


def _code_audit(b: _Builder, spec: MissionCreate) -> str:
    path = spec.inputs.paths[0]
    t1 = b.add(
        "Inventario de archivos",
        f"Listar los archivos de {path}",
        "programming",
        "files.list",
        params={"path": path},
        acceptance=[{"type": "claim_min", "claim": "files_total", "min": 1}],
        expected="Lista de archivos del proyecto",
        priority=5,
    )
    t2 = b.add(
        "Revisión de código",
        "Comprobar sintaxis y estilo de todo el código Python",
        "programming",
        "code.check",
        params={"path": path},
        deps=[t1],
        acceptance=[{"type": "claims_match", "claim": "python_files", "with": t1}],
        expected="Errores de sintaxis y avisos de estilo",
    )
    t3 = b.add(
        "Análisis de seguridad",
        "Buscar secretos y patrones de código inseguro",
        "security",
        "security.scan",
        params={"path": path},
        deps=[t1],
        acceptance=[{"type": "data_key", "key": "files_scanned", "min": 1}],
        expected="Hallazgos con archivo, línea, gravedad y CWE",
    )
    deps = [t2, t3]
    if _has_tests(path):
        deps.append(
            b.add(
                "Pruebas",
                "Ejecutar las pruebas del proyecto con pytest",
                "programming",
                "tests.run",
                params={"path": path},
                deps=[t2],
                acceptance=[{"type": "claim_true", "claim": "tests_ok"}],
                expected="Resultado de pytest",
                required=False,
            )
        )
    deps.append(
        b.add(
            "Experiencias anteriores",
            "Consultar en la memoria auditorías o errores anteriores relacionados",
            "research",
            "memory.search",
            params={"query": spec.objective[:300]},
            acceptance=[],
            required=False,
            priority=2,
        )
    )
    deps.append(
        b.add(
            "Interpretación experta",
            "Explicar los hallazgos de seguridad y priorizar correcciones",
            "security",
            MODEL,
            deps=[t3],
            required=False,
            expected="Recomendaciones priorizadas",
        )
    )
    return b.add(
        "Informe de auditoría",
        "Consolidar los resultados en un informe",
        "research",
        REPORT,
        params={"name": "auditoria"},
        deps=deps,
        acceptance=[{"type": "file_exists", "path": "informes/auditoria.md"}],
        expected="informes/auditoria.md",
    )


def _data_trading(b: _Builder, spec: MissionCreate) -> str:
    data = spec.inputs.data_file or ""
    t1 = b.add(
        "Estadística descriptiva",
        f"Analizar las columnas numéricas de {data}",
        "trading",
        "data.stats",
        params={"path": data},
        acceptance=[{"type": "claim_min", "claim": "numeric_columns", "min": 1}],
        expected="Media, desviación, mínimos y máximos por columna",
        priority=5,
    )
    t2 = b.add(
        "Backtest de cruce de medias",
        "Evaluar históricamente una estrategia SMA 5/20",
        "trading",
        "trading.backtest_sma",
        params={"path": data},
        acceptance=[{"type": "data_key", "key": "prices", "min": 22}],
        expected="Rentabilidad, operaciones y máxima caída frente a comprar y mantener",
    )
    t3 = b.add(
        "Experiencias anteriores",
        "Consultar análisis anteriores en la memoria",
        "research",
        "memory.search",
        params={"query": spec.objective[:300]},
        acceptance=[],
        required=False,
        priority=2,
    )
    t4 = b.add(
        "Interpretación y riesgos",
        "Interpretar los resultados y sus riesgos",
        "trading",
        MODEL,
        deps=[t1, t2],
        required=False,
        expected="Conclusiones con advertencias",
    )
    return b.add(
        "Informe de análisis",
        "Consolidar los resultados",
        "research",
        REPORT,
        params={"name": "analisis"},
        deps=[t1, t2, t3, t4],
        acceptance=[{"type": "file_exists", "path": "informes/analisis.md"}],
        expected="informes/analisis.md",
    )


def _software(b: _Builder, spec: MissionCreate) -> str:
    trading = "trading" in normalize(spec.objective) or "financ" in normalize(spec.objective)

    def m(title: str, objective: str, agent: str, deps: list[str], save: str) -> str:
        return b.add(
            title,
            objective,
            agent,
            MODEL,
            params={"save_as": save},
            deps=deps,
            acceptance=[{"type": "output_nonempty"}, {"type": "file_exists", "path": save}],
            expected=save,
        )

    t1 = m(
        "Investigar requisitos",
        "Requisitos funcionales y no funcionales",
        "research",
        [],
        "docs/requisitos.md",
    )
    t2 = m(
        "Definir arquitectura",
        "Componentes, tecnologías y su justificación",
        "programming",
        [t1],
        "docs/arquitectura.md",
    )
    t3 = m(
        "Diseñar base de datos",
        "Tablas, relaciones e índices",
        "programming",
        [t2],
        "docs/base-de-datos.md",
    )
    t4 = m(
        "Desarrollar backend",
        "Código del backend con su estructura",
        "programming",
        [t3],
        "src/backend.md",
    )
    t5 = m(
        "Desarrollar interfaz",
        "Pantallas y componentes de la interfaz",
        "programming",
        [t2],
        "src/interfaz.md",
    )
    last = [t4, t5]
    if trading:
        t6 = m(
            "Integrar datos financieros",
            "Fuentes de datos y su integración",
            "trading",
            [t4],
            "docs/datos.md",
        )
        last = [
            m(
                "Implementar indicadores",
                "Indicadores técnicos y su cálculo",
                "trading",
                [t6],
                "src/indicadores.md",
            ),
            t5,
        ]
    t8 = b.add(
        "Ejecutar pruebas",
        "Ejecutar las pruebas del código generado",
        "programming",
        "tests.run",
        deps=last,
        acceptance=[{"type": "claim_true", "claim": "tests_ok"}],
        required=False,
    )
    t9 = b.add(
        "Revisar seguridad",
        "Analizar la seguridad del código generado",
        "security",
        "security.scan",
        deps=last,
        acceptance=[{"type": "data_key", "key": "files_scanned", "min": 1}],
    )
    return b.add(
        "Entregar aplicación",
        "Consolidar entregables e informe",
        "research",
        REPORT,
        params={"name": "entrega"},
        deps=[t8, t9],
        acceptance=[{"type": "file_exists", "path": "informes/entrega.md"}],
    )


def _media(b: _Builder, spec: MissionCreate) -> str:
    deps = [
        b.add(
            "Experiencias anteriores",
            "Consultar estrategias y resultados anteriores",
            "research",
            "memory.search",
            params={"query": spec.objective[:300]},
            acceptance=[],
            required=False,
        )
    ]
    if spec.inputs.text or spec.inputs.data_file:
        params = {"text": spec.inputs.text} if spec.inputs.text else {"path": spec.inputs.data_file}
        deps.append(
            b.add(
                "Análisis del contenido",
                "Analizar el texto o guion aportado",
                "media",
                "content.analyze",
                params=params,
                acceptance=[{"type": "claim_min", "claim": "words", "min": 5}],
            )
        )
    deps.append(
        b.add(
            "Estrategia de contenido",
            "Estrategia, tendencias y monetización realistas para las plataformas indicadas",
            "media",
            MODEL,
            deps=deps[:],
            expected="Estrategia con acciones medibles",
        )
    )
    return b.add(
        "Informe de contenido",
        "Consolidar la estrategia",
        "research",
        REPORT,
        params={"name": "contenido"},
        deps=deps,
        acceptance=[{"type": "file_exists", "path": "informes/contenido.md"}],
    )


def _research(b: _Builder, spec: MissionCreate) -> str:
    deps = [
        b.add(
            "Buscar en la memoria",
            "Recuerdos y experiencias relacionadas",
            "research",
            "memory.search",
            params={"query": spec.objective[:300]},
            acceptance=[],
            required=False,
        )
    ]
    for path in spec.inputs.paths[:3]:
        deps.append(
            b.add(
                f"Buscar en {Path(path).name}",
                "Buscar en la documentación aportada",
                "research",
                "docs.search",
                params={"query": spec.objective[:200], "path": path},
            )
        )
    deps.append(
        b.add(
            "Síntesis y comparación",
            "Comparar las fuentes y sintetizar",
            "research",
            MODEL,
            deps=deps[:],
            expected="Síntesis con fuentes",
        )
    )
    return b.add(
        "Informe de investigación",
        "Consolidar la investigación",
        "research",
        REPORT,
        params={"name": "investigacion"},
        deps=deps,
        acceptance=[{"type": "file_exists", "path": "informes/investigacion.md"}],
    )


def _simple(b: _Builder, spec: MissionCreate, text: str) -> str:
    if spec.inputs.data_file:
        return b.add(
            "Estadística descriptiva",
            spec.objective,
            "trading",
            "data.stats",
            params={"path": spec.inputs.data_file},
            acceptance=[{"type": "claim_min", "claim": "numeric_columns", "min": 1}],
        )
    if spec.inputs.paths:
        return b.add(
            "Inventario de archivos",
            spec.objective,
            "programming",
            "files.list",
            params={"path": spec.inputs.paths[0]},
            acceptance=[{"type": "claim_min", "claim": "files_total", "min": 1}],
        )
    if re.search(r"\b(memoria|recuerd|recordar|que sabes)\w*", text):
        return b.add(
            "Buscar en la memoria",
            spec.objective,
            "research",
            "memory.search",
            params={"query": spec.objective[:300]},
        )
    agent = next(
        (
            a
            for a, p in (
                ("programming", r"codigo|funcion|programa|script"),
                ("trading", r"mercado|bolsa|accion|cripto"),
                ("media", r"youtube|tiktok|video|contenido"),
                ("security", r"seguridad|vulnerab"),
            )
            if re.search(p, text)
        ),
        "research",
    )
    return b.add("Responder", spec.objective, agent, MODEL)


TEMPLATE_BUILDERS: dict[str, Callable[[_Builder, MissionCreate], str]] = {
    "code_audit": _code_audit,
    "data_trading": _data_trading,
    "software": _software,
    "media": _media,
    "research": _research,
}
EXPECTED = {
    "code_audit": "Informe de auditoría con inventario, errores, hallazgos de seguridad (CWE), "
    "pruebas y revisión independiente",
    "data_trading": "Informe con estadística, backtest educativo, interpretación y revisión",
    "software": "Documentos y código de la aplicación, pruebas, revisión de seguridad e informe "
    "de entrega",
    "media": "Estrategia de contenido realista e informe revisado",
    "research": "Síntesis con fuentes e informe revisado",
    "simple": "Respuesta directa a la petición",
    "model_plan": "Resultado de las tareas planificadas por el modelo, revisado",
}


def register_template(
    name: str,
    pattern: str,
    builder: Callable[[_Builder, MissionCreate], str],
    expected: str,
) -> None:
    """Añade un tipo de misión (tiene prioridad sobre los existentes) sin tocar el resto."""
    TEMPLATES.insert(0, (name, pattern))
    TEMPLATE_BUILDERS[name] = builder
    EXPECTED[name] = expected


def choose_template(spec: MissionCreate, text: str) -> str:
    for name, pattern in TEMPLATES:
        if not re.search(pattern, text):
            continue
        if name == "code_audit" and not spec.inputs.paths:
            continue
        if name == "data_trading" and not spec.inputs.data_file:
            continue
        if (
            name == "research"
            and not spec.inputs.paths
            and re.search(r"\b(memoria|recuerd\w*)\b", text)
        ):
            continue  # una consulta a la memoria es una tarea sencilla, no una investigación
        return name
    return "simple"


def plan_mission(
    spec: MissionCreate,
    *,
    model_planner: Callable[[MissionCreate], list[TaskSpec] | None] | None = None,
) -> Plan:
    text = normalize(spec.objective + " " + spec.description)
    template = choose_template(spec, text)
    b = _Builder()
    notes: list[str] = []
    final = ""
    if template == "simple" and len(spec.objective.split()) >= 25 and model_planner is not None:
        proposal = model_planner(spec)
        if proposal:
            b.tasks, template = proposal, "model_plan"
            final = proposal[-1].key
            notes.append("Plan propuesto por un modelo (Model Router) y validado")
    if not b.tasks:
        final = (
            _simple(b, spec, text) if template == "simple" else TEMPLATE_BUILDERS[template](b, spec)
        )
    risks = _risks(text)
    for risk in risks:
        if risk["level"] == 3 and risk["kind"] != "delete":
            b.add(
                f"Acción no permitida: {risk['label']}",
                f"La misión pide {risk['label']}. STANLEY no tiene herramienta autorizada "
                "para ello y no lo hará; si lo necesitas, hazlo tú.",
                "review",
                "external.blocked",
                required=False,
                acceptance=[],
                priority=1,
            )
    complexity = (
        "simple"
        if len(b.tasks) == 1
        else "complex"
        if len(b.tasks) > 6 or template == "software"
        else "medium"
    )
    review = spec.review == "always" or (spec.review == "auto" and complexity != "simple")
    if review:
        b.add(
            "Revisión independiente",
            "Verificar cada resultado contra sus criterios de "
            "aceptación y detectar contradicciones",
            "review",
            REVIEW,
            deps=[k for k in (final,) if k],
            acceptance=[{"type": "claim_true", "claim": "review_approved"}],
            expected="Veredicto de revisión con evidencias",
            priority=4,
        )
    if len(b.tasks) > spec.limits.max_tasks:
        raise ValueError(
            f"El plan tiene {len(b.tasks)} tareas; el límite es {spec.limits.max_tasks}"
        )
    validate(b.tasks)
    model_tasks = [t for t in b.tasks if t.action == MODEL]
    levels = {1: 0, 2: 0, 3: 0}
    for task in b.tasks:
        levels[level_of(task)] += 1
    resources = {
        "tasks": len(b.tasks),
        "model_tasks": len(model_tasks),
        "token_estimate": sum(AGENTS[t.agent].limits["max_tokens"] for t in model_tasks),
        "token_budget": spec.limits.token_budget,
        "tools": sorted({t.action for t in b.tasks}),
        "agents": sorted({t.agent for t in b.tasks}),
        "max_parallel": spec.limits.max_parallel,
        "levels": levels,
        "max_duration_s": spec.limits.max_duration_s,
    }
    if resources["token_estimate"] > spec.limits.token_budget:
        notes.append("El presupuesto de tokens no alcanza para todas las tareas con modelo")
    return Plan(
        name=(spec.name or spec.objective[:80]).strip(),
        objective=spec.objective,
        expected_result=EXPECTED[template],
        complexity=complexity,
        template=template,
        tasks=b.tasks,
        risks=risks,
        resources=resources,
        notes=notes,
    )


def level_of(task: TaskSpec) -> int:
    tool = TOOLS.get(task.action)
    return tool.level if tool else 1


def validate(tasks: list[TaskSpec]) -> None:
    keys = [t.key for t in tasks]
    if len(set(keys)) != len(keys):
        raise ValueError("Claves de tarea repetidas")
    for task in tasks:
        if task.agent not in AGENTS:
            raise ValueError(f"Agente inexistente: {task.agent}")
        if task.action not in TOOLS and task.action not in SPECIAL_ACTIONS:
            raise ValueError(f"Acción desconocida: {task.action}")
        if task.action in TOOLS and not AGENTS[task.agent].can_use(task.action):
            raise ValueError(f"{task.agent} no está autorizado a usar {task.action}")
        missing = [d for d in task.depends_on if d not in keys]
        if missing:
            raise ValueError(f"{task.key} depende de tareas inexistentes: {missing}")
    done: set[str] = set()
    pending = list(tasks)
    while pending:
        ready = [t for t in pending if all(d in done for d in t.depends_on)]
        if not ready:
            raise ValueError("El plan tiene dependencias circulares")
        for task in ready:
            done.add(task.key)
            pending.remove(task)


def parse_inputs(goal: str) -> dict[str, Any]:
    """Rutas y archivo de datos mencionados en un objetivo (contrato ``MissionEngine``)."""
    paths, data_file = [], None
    for raw in re.findall(r"[\"«']([^\"»']+)[\"»']|(\S+)", goal):
        token = (raw[0] or raw[1]).strip(".,;:()")
        candidate = Path(token).expanduser()
        if not candidate.is_absolute() or not candidate.exists():
            continue
        if candidate.suffix.lower() in {".csv", ".tsv"}:
            data_file = str(candidate)
        else:
            paths.append(str(candidate))
    return {"paths": paths[:10], "data_file": data_file}
