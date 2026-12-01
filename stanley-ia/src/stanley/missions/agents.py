"""Agentes especializados (extensibles).

Cada agente tiene identidad, especialidad, instrucciones propias, preferencia de modelo (el Model
Router elige el concreto), herramientas autorizadas, límites y memoria privada (recuerdos con la
etiqueta ``agent:<id>``). Para añadir una especialidad basta con :func:`register_agent`: el
Orchestrator y el planificador la usan sin cambiar el resto del sistema.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

COMMON_TOOLS = ("memory.search", "memory.project", "report.write")


@dataclass(frozen=True)
class AgentSpec:
    id: str
    name: str
    specialty: str
    instructions: str
    task_type: str  # capacidad que se pide al Model Router
    tools: tuple[str, ...]
    model_strategy: str = "recommended"
    model_key: str | None = None  # modelo concreto (proveedor/id); None = lo elige el Router
    limits: dict[str, Any] = field(
        default_factory=lambda: {"max_tokens": 1500, "max_model_calls": 3, "timeout_s": 300}
    )

    def can_use(self, tool: str) -> bool:
        return tool in self.tools or tool in COMMON_TOOLS or tool == "model.complete"


AGENTS: dict[str, AgentSpec] = {}


def register_agent(spec: AgentSpec) -> AgentSpec:
    if not spec.id.replace("_", "").isalnum() or len(spec.id) > 40:
        raise ValueError(f"Identificador de agente inválido: {spec.id!r}")
    AGENTS[spec.id] = spec
    return spec


for _spec in (
    AgentSpec(
        "research",
        "Research Agent",
        "Investigación, recopilación de información, análisis documental y comparación de fuentes",
        "Investiga con rigor. Cita de dónde sale cada dato (memoria, documento, herramienta). "
        "Distingue hechos de suposiciones y señala lo que no se pudo verificar.",
        "research",
        ("docs.search", "files.list", "files.read"),
    ),
    AgentSpec(
        "programming",
        "Programming Agent",
        "Desarrollo de software, escritura de código, depuración y pruebas",
        "Escribe código claro y probado. No ejecutes nada fuera del espacio de trabajo de la "
        "misión. Explica qué cambias y por qué.",
        "programming",
        (
            "files.list",
            "files.read",
            "files.create",
            "files.modify",
            "code.check",
            "tests.run",
            "scripts.run",
            "docs.search",
        ),
    ),
    AgentSpec(
        "trading",
        "Trading Agent",
        "Análisis de mercados, estadísticas, estrategias y datos financieros",
        "Analiza datos con estadística verificable. Nunca operes con dinero real: cualquier "
        "operación real es de nivel 3 y no hay herramienta para ella. Advierte de los riesgos.",
        "trading",
        ("data.stats", "trading.backtest_sma", "files.read", "files.list"),
    ),
    AgentSpec(
        "media",
        "Media Agent",
        "Contenido, estrategias de YouTube, Facebook y TikTok, tendencias y monetización",
        "Propón estrategias realistas y medibles. No publiques nada: publicar es nivel 3. No "
        "inventes cifras de audiencia.",
        "writing",
        ("content.analyze", "files.read", "docs.search"),
    ),
    AgentSpec(
        "security",
        "Security Agent",
        "Evaluación de riesgos, revisión de código y detección de vulnerabilidades",
        "Busca vulnerabilidades y secretos con evidencias (archivo y línea). Solo análisis "
        "defensivo sobre lo autorizado.",
        "cybersecurity",
        ("security.scan", "code.check", "files.list", "files.read"),
    ),
    AgentSpec(
        "review",
        "Review Agent",
        "Auditoría independiente de resultados, revisión de calidad y detección de errores",
        "Verifica cada resultado contra sus criterios de aceptación con evidencias propias. No "
        "aceptes nada por venir de otro agente.",
        "analysis",
        ("review.verify", "files.read", "files.list"),
        model_strategy="most_capable",
    ),
):
    register_agent(_spec)
