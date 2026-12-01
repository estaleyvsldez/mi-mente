"""Tool Manager: registro, validación, permisos y ejecución controlada de herramientas.

Ninguna herramienta se ejecuta sin pasar por aquí. Cada una declara identificador, nombre,
descripción, esquema de entrada (modelo Pydantic con ``extra="forbid"``), formato de salida,
nivel de permiso del núcleo (N0–N3), riesgo, tiempo máximo, módulo responsable, disponibilidad y,
opcionalmente, una verificación de evidencias.

* **Validación:** los parámetros se validan contra el esquema; campos desconocidos → error.
* **Permisos:** cada herramienta es una acción del ``PermissionPolicy`` del núcleo
  (``core.tool.<id>``). N0/N1 se permiten; N2/N3 exigen aprobación humana de un solo uso ligada a
  la misión, el paso y los parámetros; las peticiones de un actor de IA son de origen no confiable.
* **Ejecución:** con tiempo límite. No hay ninguna herramienta de ejecución arbitraria de comandos.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from stanley.kernel import Action, ActionRequest, Decision, Level, PermissionPolicy
from stanley.kernel.actors import AI_ACTORS as _AI_ACTORS
from stanley.kernel.actors import is_human, is_untrusted_origin

_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")

AI_ACTORS = _AI_ACTORS  # reexportado por compatibilidad
MAX_TIMEOUT = 120.0


class ToolParams(BaseModel):
    """Base de los esquemas de entrada: rechaza campos desconocidos y recorta espacios."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoParams(ToolParams):
    pass


@dataclass
class ToolResult:
    data: Any
    summary: str
    evidence: dict[str, Any] = field(default_factory=dict)
    needs_approval: dict[str, Any] | None = None  # aprobación delegada (p. ej. confirmación CYBER)


@dataclass(frozen=True)
class ToolContext:
    mission_id: str
    step_id: str
    actor: str


ToolFunction = Callable[[Any, ToolContext], ToolResult]
VerifyFunction = Callable[[ToolResult, Any], tuple[bool, str]]


def _always_available() -> tuple[bool, str]:
    return True, ""


@dataclass(frozen=True)
class ToolSpec:
    id: str
    name: str
    description: str
    params: type[ToolParams]
    output: str
    level: Level
    risk: Literal["low", "medium", "high"]
    timeout_s: float
    module: str
    run: ToolFunction
    available: Callable[[], tuple[bool, str]] = _always_available
    verify: VerifyFunction | None = None

    def describe(self) -> dict[str, Any]:
        ok, reason = self.available()
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "parameters": sorted(self.params.model_fields),
            "input_schema": self.params.model_json_schema(),
            "output": self.output,
            "permission": self.level.name,
            "risk": self.risk,
            "timeout_s": self.timeout_s,
            "module": self.module,
            "available": ok,
            "unavailable_reason": reason or None,
            "verifies_evidence": self.verify is not None,
        }


class ToolError(Exception):
    """Error de uso de una herramienta (no recuperable)."""


class ToolTimeout(TimeoutError):
    """La herramienta superó su tiempo máximo (recuperable)."""


def binding(mission_id: str, step_id: str, tool_id: str, params: dict[str, Any]) -> str:
    raw = json.dumps([mission_id, step_id, tool_id, params], sort_keys=True, default=str)
    return "core:" + hashlib.sha256(raw.encode()).hexdigest()[:32]


class ToolManager:
    def __init__(self, policy: PermissionPolicy) -> None:
        self.policy = policy
        self._tools: dict[str, ToolSpec] = {}
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="core-tool")

    def register(self, spec: ToolSpec) -> None:
        if not _ID.fullmatch(spec.id):
            raise ToolError(f"Identificador de herramienta inválido: {spec.id!r}")
        if spec.id in self._tools:
            raise ToolError(f"Herramienta duplicada: {spec.id}")
        if spec.level is Level.FORBIDDEN:
            raise ToolError("No se registran herramientas prohibidas")
        if not 0 < spec.timeout_s <= MAX_TIMEOUT:
            raise ToolError(f"Tiempo máximo fuera de rango (0, {MAX_TIMEOUT}] s")
        if not issubclass(spec.params, ToolParams):
            raise ToolError("El esquema de entrada debe heredar de ToolParams")
        self.policy.register(Action(f"core.tool.{spec.id}", spec.level, spec.description))
        self._tools[spec.id] = spec

    def get(self, tool_id: str) -> ToolSpec:
        spec = self._tools.get(tool_id)
        if spec is None:
            raise ToolError(f"Herramienta no registrada: {tool_id!r}")
        return spec

    def describe(self) -> list[dict[str, Any]]:
        return [spec.describe() for spec in sorted(self._tools.values(), key=lambda s: s.id)]

    def validate(self, tool_id: str, params: dict[str, Any]) -> ToolParams:
        spec = self.get(tool_id)
        try:
            return spec.params.model_validate(params)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in e['loc']) or 'params'}: {e['msg']}"
                for e in exc.errors()
            )
            raise ToolError(f"Parámetros inválidos para {tool_id}: {problems}") from None

    def authorize(self, tool_id: str, actor: str, bound_to: str) -> Decision:
        spec = self.get(tool_id)
        request = ActionRequest(
            f"core.tool.{spec.id}",
            actor,
            target=bound_to,
            untrusted_origin=is_untrusted_origin(actor),
        )
        return self.policy.authorize(request)

    def grant(self, tool_id: str, approved_by: str, bound_to: str) -> None:
        if not is_human(approved_by):
            raise ToolError("Solo una persona puede aprobar una acción sensible")
        spec = self.get(tool_id)
        self.policy.grant(
            f"core.tool.{spec.id}",
            approved_by,
            target=bound_to,
            single_use=True,
            second_factor=spec.level is Level.N3,
        )

    def invoke(self, tool_id: str, params: ToolParams, ctx: ToolContext) -> ToolResult:
        spec = self.get(tool_id)
        ok, reason = spec.available()
        if not ok:
            raise ToolError(f"Herramienta no disponible: {reason}")
        future = self._executor.submit(spec.run, params, ctx)
        try:
            return future.result(timeout=spec.timeout_s)
        except FutureTimeout:
            future.cancel()
            raise ToolTimeout(f"{tool_id} superó {spec.timeout_s} s") from None

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
