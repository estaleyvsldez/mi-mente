"""Project Planner: divide el proyecto en fases, módulos, componentes, tareas y subtareas.

Cada nodo tiene dependencias, pruebas y entregables, y la **etapa** del pipeline que lo ejecuta
(``analyze``, ``design``, ``plan``, ``generate``, ``test``, ``debug``, ``review``, ``verify``,
``deliver``). El motor actualiza los estados al ejecutar cada etapa, y todo se guarda en la base
de datos: el proyecto se puede reanudar desde la última etapa completada.

Estados: ``pending``, ``planning``, ``running``, ``testing``, ``completed``, ``failed``,
``blocked``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stanley.dev.architect import ArchitectureDesign
from stanley.dev.spec import ProductSpec

STATUSES = ("pending", "planning", "running", "testing", "completed", "failed", "blocked")
STAGES = ("analyze", "design", "plan", "generate", "test", "debug", "review", "verify", "deliver")


@dataclass
class PlanNode:
    key: str
    level: str  # phase | module | component | task | subtask
    title: str
    stage: str
    depends_on: list[str] = field(default_factory=list)
    tests: list[str] = field(default_factory=list)
    deliverables: list[str] = field(default_factory=list)
    status: str = "pending"

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class _Plan:
    def __init__(self) -> None:
        self.nodes: list[PlanNode] = []
        self._counters: dict[str, int] = {}

    def add(self, parent: str, level: str, title: str, stage: str, **kw: Any) -> str:
        n = self._counters.get(parent, 0) + 1
        self._counters[parent] = n
        key = f"{parent}.{n}" if parent else str(n)
        self.nodes.append(PlanNode(key, level, title, stage, **kw))
        return key


def build_plan(spec: ProductSpec, design: ArchitectureDesign) -> list[PlanNode]:
    p = _Plan()
    phase = p.add("", "phase", "Análisis y diseño", "analyze")
    analysis = p.add(
        phase,
        "task",
        "Analizar la idea y los requisitos",
        "analyze",
        deliverables=["Especificación de producto", "Preguntas y supuestos"],
    )
    arch = p.add(
        phase,
        "task",
        "Diseñar la arquitectura",
        "design",
        depends_on=[analysis],
        deliverables=["ARCHITECTURE.md", "Diagramas", "Decisiones"],
    )
    planned = p.add(
        phase,
        "task",
        "Planificar el proyecto",
        "plan",
        depends_on=[arch],
        deliverables=["Plan con dependencias"],
    )

    phase = p.add("", "phase", "Base de datos", "generate", depends_on=[planned])
    module = p.add(phase, "module", "Esquema y migraciones", "generate")
    db = p.add(
        module,
        "task",
        "Crear esquema, índices y migración inicial",
        "generate",
        tests=["test_db.MigrationTests"],
        deliverables=["db.py"],
    )
    for table in design.database:
        p.add(
            db,
            "subtask",
            f"Tabla {table['table']} ({len(table['columns'])} columnas)",
            "generate",
            tests=[f"integridad de {table['table']}"],
        )

    phase = p.add("", "phase", "Backend", "generate", depends_on=[db])
    auth_mod = p.add(phase, "module", "Autenticación y usuarios", "generate")
    auth = p.add(
        auth_mod,
        "task",
        "Registro, sesión, roles y gestión de usuarios",
        "generate",
        tests=["test_api.AuthTests"],
        deliverables=["app.py (auth)"],
    )
    entity_tasks = []
    for e in spec.entities:
        module = p.add(phase, "module", e.label_plural, "generate")
        comp = p.add(module, "component", f"API de {e.label_plural}", "generate", depends_on=[auth])
        crud = p.add(
            comp,
            "task",
            "Crear, listar, detalle, modificar y eliminar",
            "generate",
            tests=[f"test_api.{e.name.capitalize()}Tests"],
        )
        p.add(crud, "subtask", "Validación de campos y referencias", "generate")
        p.add(crud, "subtask", "Permisos por rol y visibilidad", "generate")
        if e.transitions:
            p.add(
                comp,
                "task",
                f"Flujo: {' → '.join(e.states)}",
                "generate",
                depends_on=[crud],
                tests=[f"transiciones de {e.label_plural}"],
            )
        if e.computed:
            p.add(
                comp,
                "task",
                f"Calculados: {', '.join(c.label for c in e.computed)}",
                "generate",
                depends_on=[crud],
            )
        entity_tasks.append(crud)
    stats = p.add(
        phase,
        "task",
        "Estadísticas del panel y tareas en segundo plano",
        "generate",
        depends_on=entity_tasks,
        tests=["test_api.StatsTests"],
    )

    phase = p.add("", "phase", "Frontend", "generate", depends_on=[stats])
    module = p.add(phase, "module", "Aplicación web", "generate")
    shell = p.add(
        module,
        "component",
        "Estructura, navegación por rol y sesión",
        "generate",
        deliverables=["index.html", "app.js", "styles.css"],
    )
    p.add(shell, "task", "Inicio de sesión y registro con validación", "generate")
    for e in spec.entities:
        p.add(
            shell, "task", f"Pantalla de {e.label_plural}: tabla, formulario y acciones", "generate"
        )
    ui_admin = p.add(shell, "task", "Panel administrativo y estadísticas", "generate")

    phase = p.add("", "phase", "Pruebas", "test", depends_on=[ui_admin])
    tests = p.add(phase, "module", "Suite automática", "test")
    unit = p.add(
        tests,
        "task",
        "Unitarias, de integración y de extremo a extremo (API)",
        "test",
        deliverables=["tests/"],
    )
    for kind in ("Lint y compilación", "Tipos (si hay comprobador)", "Rendimiento de la API"):
        p.add(tests, "task", kind, "test", depends_on=[unit])
    debug = p.add(
        phase,
        "task",
        "Depurar los errores encontrados y repetir las pruebas",
        "debug",
        depends_on=[unit],
    )

    phase = p.add("", "phase", "Calidad y entrega", "review", depends_on=[debug])
    review = p.add(
        phase,
        "task",
        "Revisión de código y de seguridad",
        "review",
        deliverables=["Informe de revisión"],
    )
    verify = p.add(
        phase,
        "task",
        "Arrancar la aplicación y verificarla de verdad",
        "verify",
        depends_on=[review],
        tests=["salud", "flujo de la API", "página"],
    )
    p.add(
        phase,
        "task",
        "Documentación e informe final",
        "deliver",
        depends_on=[verify],
        deliverables=["README.md", "ARCHITECTURE.md", "API.md", "INFORME.md"],
    )
    return p.nodes
