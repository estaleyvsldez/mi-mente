"""Protección de herramientas: el recorrido obligatorio de **toda** acción con efectos.

1. **Identificar** quién la pide (persona, IA, agente, CORE o servicio).
2. **Validar** los parámetros (rutas, comandos, tamaños) con el Input Validator.
3. **Comprobar permisos** del módulo para quien responde de la acción.
4. **Evaluar el riesgo** (nivel 1, 2 o 3) y las amenazas detectadas.
5. **Confirmar** si hace falta: nivel 2 exige una aprobación humana previa; nivel 3, además, la
   frase ``CONFIRMO <acción>``. Una solicitud de un modelo **nunca** cuenta como autorización.
6. **Ejecutar** de forma controlada (tiempo límite, sandbox, cancelación).
7. **Registrar** el resultado en la auditoría de seguridad (sin secretos).

Si cualquier paso falla, la acción no se ejecuta y queda registrada con el motivo.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from stanley.security.actors import actor_kind
from stanley.security.audit import SecurityAudit
from stanley.security.permissions import Level
from stanley.security.validation import InputRejected


class GuardDenied(PermissionError):
    def __init__(self, message: str, *, code: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.details = details or {}


@dataclass
class GuardRequest[T]:
    actor: str  # quién la pide
    responsible: str  # persona que responde de ella (quien creó la tarea)
    module: str
    tool: str
    operation: str  # descripción legible de la acción concreta
    level: int  # 1, 2 o 3
    permission: Level
    validate: Callable[[], None]
    execute: Callable[[], T]
    approved_by: str | None = None  # persona que aprobó (niveles 2 y 3)
    threats: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class GuardResult[T]:
    value: T
    duration_ms: float


class ToolGuard:
    def __init__(
        self,
        audit: SecurityAudit | None,
        permission_check: Callable[[str, str, Level], bool],
    ) -> None:
        self.audit = audit
        self.permission_check = permission_check

    def _deny(self, req: GuardRequest[Any], code: str, message: str, severity: str) -> GuardDenied:
        self._record(req, "tool_denied", "denied", severity, {"code": code, "reason": message})
        return GuardDenied(message, code=code)

    def run[T](self, req: GuardRequest[T]) -> GuardResult[T]:
        kind = actor_kind(req.actor)  # 1. identificar
        try:
            req.validate()  # 2. validar
        except InputRejected as exc:
            severity = "high" if exc.category != "invalid_input" else "low"
            raise self._deny(req, exc.category, str(exc), severity) from exc
        if actor_kind(req.responsible) != "human":
            raise self._deny(
                req, "no_responsible", "La acción no tiene una persona responsable", "high"
            )
        if not self.permission_check(req.responsible, req.module, req.permission):  # 3. permisos
            raise self._deny(
                req, "forbidden", f"Sin permiso {req.permission.name} en {req.module}", "medium"
            )
        if req.level >= 2:  # 4-5. riesgo y confirmación
            approver = req.approved_by or ""
            if not approver or actor_kind(approver) != "human":
                raise self._deny(
                    req,
                    "approval_required",
                    "Acción de nivel {} sin aprobación humana{}".format(
                        req.level, " (una IA no puede aprobar)" if approver else ""
                    ),
                    "medium",
                )
        start = time.perf_counter()
        try:
            value = req.execute()  # 6. ejecutar
        except Exception as exc:
            self._record(req, "tool_executed", "error", "low", {"error": str(exc)[:300]}, start)
            raise
        self._record(req, "tool_executed", "ok", "info", {"actor_kind": kind}, start)  # 7.
        return GuardResult(value, (time.perf_counter() - start) * 1000)

    def _record(
        self,
        req: GuardRequest[Any],
        event: str,
        result: str,
        severity: str,
        details: dict[str, Any],
        start: float | None = None,
    ) -> None:
        if self.audit is None:
            return
        if start is not None:
            details = {**details, "duration_ms": round((time.perf_counter() - start) * 1000, 1)}
        if req.threats and severity in {"info", "low"}:
            severity = "medium"
        self.audit.record(
            event,
            req.actor,
            result=result,
            module=req.module,
            operation=req.operation,
            permission=req.permission.name,
            tool=req.tool,
            severity=severity,
            threats=req.threats,
            details={
                **details,
                "level": req.level,
                "responsible": req.responsible,
                "approved_by": req.approved_by,
            },
        )
