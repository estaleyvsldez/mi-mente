"""Capability Analyzer: qué necesita una tarea y qué ofrece de verdad cada modelo.

Las capacidades de un modelo solo cuentan si están **declaradas** (por el proveedor o por el
usuario, con fuente) o **medidas** (STANLEY las ha visto funcionar). El nombre del modelo no se
usa para deducir nada.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from stanley.router.models import ModelInfo

Complexity = Literal["simple", "normal", "complex"]

# tarea -> (capacidades principales: basta una; capacidades secundarias: suman)
TASKS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "general": (frozenset({"general"}), frozenset()),
    "programming": (frozenset({"programming"}), frozenset({"reasoning"})),
    "trading": (frozenset({"trading", "analysis", "math"}), frozenset({"reasoning", "math"})),
    "cybersecurity": (
        frozenset({"cybersecurity"}),
        frozenset({"analysis", "reasoning", "programming"}),
    ),
    "research": (frozenset({"research"}), frozenset({"analysis", "writing"})),
    "analysis": (frozenset({"analysis"}), frozenset({"reasoning"})),
    "reasoning": (frozenset({"reasoning"}), frozenset({"math"})),
    "writing": (frozenset({"writing"}), frozenset()),
    "math": (frozenset({"math"}), frozenset({"reasoning"})),
    "vision": (frozenset({"vision"}), frozenset()),
    "tools": (frozenset({"tools"}), frozenset()),
    "json": (frozenset({"json"}), frozenset()),
}
_COMPLEX = re.compile(
    r"\b(arquitectura|diseña|demuestra|optimiza|en profundidad|paso a paso|refactoriza|"
    r"auditor[ií]a|estrategia|backtest|investiga|compara|analiza)\w*",
    re.IGNORECASE,
)
TEXT_CAPABILITIES = frozenset(
    {
        "general",
        "programming",
        "analysis",
        "research",
        "reasoning",
        "writing",
        "math",
        "trading",
        "cybersecurity",
    }
)
DEMANDING = frozenset({"programming", "trading", "cybersecurity", "reasoning", "research", "math"})


@dataclass(frozen=True)
class TaskProfile:
    task_type: str
    primary: frozenset[str]
    secondary: frozenset[str]
    complexity: Complexity
    est_input_tokens: int
    needs_json: bool = False
    needs_vision: bool = False
    long_context: bool = False
    notes: list[str] = field(default_factory=list)


def analyze(
    task_type: str,
    text: str,
    *,
    est_input_tokens: int,
    complexity: str = "auto",
    needs_json: bool = False,
) -> TaskProfile:
    primary, secondary = TASKS.get(task_type, TASKS["general"])
    notes: list[str] = []
    if complexity in {"simple", "normal", "complex"}:
        level: Complexity = complexity  # type: ignore[assignment]
        notes.append(f"complejidad indicada: {level}")
    elif est_input_tokens > 8000 or len(_COMPLEX.findall(text)) >= 2:
        level = "complex"
        notes.append("complejidad estimada: compleja (entrada larga o petición elaborada)")
    elif task_type in DEMANDING and (est_input_tokens > 400 or _COMPLEX.search(text)):
        level = "complex"
        notes.append(f"complejidad estimada: compleja (tarea '{task_type}')")
    elif est_input_tokens < 150 and task_type in {"general", "writing"}:
        level = "simple"
        notes.append("complejidad estimada: sencilla (petición corta)")
    else:
        level = "normal"
    return TaskProfile(
        task_type=task_type,
        primary=primary,
        secondary=secondary,
        complexity=level,
        est_input_tokens=est_input_tokens,
        needs_json=needs_json,
        needs_vision=task_type == "vision",
        long_context=task_type == "research" or est_input_tokens > 16_000,
        notes=notes,
    )


@dataclass(frozen=True)
class CapabilityMatch:
    score: float  # 0..1
    matched: list[str]
    detail: str


def match(model: ModelInfo, profile: TaskProfile) -> CapabilityMatch:
    caps = model.capabilities
    hits = sorted(c for c in profile.primary if c in caps)
    text_caps = sorted(c for c in caps if c in TEXT_CAPABILITIES)
    if not hits and profile.primary == {"general"} and text_caps:  # sirve para uso general
        return CapabilityMatch(1.0, text_caps, f"capacidades de texto declaradas: {text_caps}")
    if hits:
        base = 1.0
        detail = ", ".join(f"'{c}' ({caps[c]})" for c in hits)
    elif profile.primary == {"general"} and not caps:
        base, detail = 0.5, "sin capacidades declaradas (modelo de chat sin verificar)"
    elif "general" in caps:
        base = 0.3
        detail = f"no declara {sorted(profile.primary)}; solo uso general ({caps['general']})"
    else:
        base, detail = 0.1, f"no declara {sorted(profile.primary)} (sin datos)"
    extra = [c for c in profile.secondary if c in caps]
    if profile.secondary:
        base = min(1.0, base + 0.2 * len(extra) / len(profile.secondary))
    if profile.needs_json and "json" in caps:
        base = min(1.0, base + 0.05)
    return CapabilityMatch(round(base, 3), hits + extra, detail)
