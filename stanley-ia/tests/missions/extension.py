"""Extensión de PRUEBA del Mission Engine, registrada con su API pública de extensión
(``register_agent``, ``register_tool``, ``register_template``).

Demuestra que se añaden especialidades sin tocar el sistema. Sus herramientas hacen trabajo real
y medible: esperar un tiempo dado (para comprobar paralelismo, pausas y límites) y fallar un
número de veces antes de funcionar (para comprobar reintentos). No sustituyen ninguna
integración real.
"""

from __future__ import annotations

import time
from collections import Counter
from typing import Any

from pydantic import Field

from stanley.missions.agents import AgentSpec, register_agent
from stanley.missions.models import MissionCreate
from stanley.missions.planner import register_template
from stanley.missions.tools import (
    MissionTool,
    Params,
    ToolContext,
    ToolFailure,
    ToolOutput,
    register_tool,
)

FAILS: Counter[str] = Counter()


class WaitParams(Params):
    seconds: float = Field(ge=0, le=10)
    label: str = "x"


class FlakyParams(Params):
    name: str
    fail_times: int = Field(ge=0, le=10)


def wait_tool(p: WaitParams, ctx: ToolContext) -> ToolOutput:
    start = time.monotonic()
    time.sleep(p.seconds)
    return ToolOutput(f"{p.label}: esperé {p.seconds} s", {"start": start, "end": time.monotonic()})


def flaky_tool(p: FlakyParams, ctx: ToolContext) -> ToolOutput:
    FAILS[p.name] += 1
    if FAILS[p.name] <= p.fail_times:
        raise ToolFailure(f"fallo transitorio {FAILS[p.name]}", retryable=True)
    return ToolOutput(f"{p.name}: funcionó en el intento {FAILS[p.name]}")


register_tool(MissionTool("test.wait", "Esperar (prueba)", 1, WaitParams, wait_tool))
register_tool(
    MissionTool("test.flaky", "Falla y luego funciona (prueba)", 1, FlakyParams, flaky_tool)
)
register_agent(
    AgentSpec(
        "tester",
        "Tester Agent",
        "Agente de pruebas del motor",
        "Ejecuta herramientas de prueba",
        "general",
        ("test.wait", "test.flaky"),
    )
)


def _params(spec: MissionCreate) -> dict[str, Any]:
    text = spec.inputs.text or ""
    return dict(item.split("=", 1) for item in text.split(";") if "=" in item)


def parallel(b: Any, spec: MissionCreate) -> str:
    seconds = float(_params(spec).get("s", 0.6))
    a = b.add("A", "esperar A", "tester", "test.wait", params={"seconds": seconds, "label": "A"})
    c = b.add("B", "esperar B", "tester", "test.wait", params={"seconds": seconds, "label": "B"})
    return b.add(
        "C",
        "después de A y B",
        "tester",
        "test.wait",
        params={"seconds": 0.05, "label": "C"},
        deps=[a, c],
    )


def sequence(b: Any, spec: MissionCreate) -> str:
    seconds = float(_params(spec).get("s", 0.4))
    last = ""
    for i in range(int(_params(spec).get("n", 3))):
        last = b.add(
            f"Paso {i + 1}",
            f"esperar {i + 1}",
            "tester",
            "test.wait",
            params={"seconds": seconds, "label": f"P{i + 1}"},
            deps=[last] if last else [],
        )
    return last


def flaky(b: Any, spec: MissionCreate) -> str:
    params = _params(spec)
    return b.add(
        "Inestable",
        "falla y luego funciona",
        "tester",
        "test.flaky",
        params={"name": params.get("name", "x"), "fail_times": int(params.get("fail", 1))},
    )


register_template("test_parallel", r"\bprueba paralela\b", parallel, "prueba")
register_template("test_sequence", r"\bprueba secuencial\b", sequence, "prueba")
register_template("test_flaky", r"\bprueba inestable\b", flaky, "prueba")
