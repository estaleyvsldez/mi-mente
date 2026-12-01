"""Infraestructura común de las comprobaciones: especificación, contexto y registro."""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from stanley.cyber.config import CyberSettings
from stanley.cyber.models import (
    FORBIDDEN_OPERATIONS,
    ActionRecord,
    Authorization,
    CheckOutcome,
    OperationClass,
)
from stanley.cyber.runner import IsolationLevel
from stanley.cyber.targets import Target, TargetKind
from stanley.kernel.ids import utc_now


@dataclass
class CheckContext:
    target: Target
    params: dict[str, Any]
    settings: CyberSettings
    authorization: Authorization
    outcome: CheckOutcome = field(default_factory=CheckOutcome)

    def action(self, kind: str, detail: str) -> None:
        self.outcome.actions.append(ActionRecord(utc_now().isoformat(), kind, detail))


CheckFunction = Callable[[CheckContext], None]


@dataclass(frozen=True)
class CheckSpec:
    id: str
    title: str
    description: str
    phase: int
    domain: str  # defense, web, network, logs, config
    operation: OperationClass
    target_kinds: frozenset[TargetKind]
    isolation: IsolationLevel
    run: CheckFunction
    params: dict[str, str] = field(default_factory=dict)  # nombre -> descripción
    platforms: frozenset[str] | None = None  # None = todas

    def supports_platform(self) -> bool:
        return (
            self.platforms is None
            or sys.platform in self.platforms
            or any(sys.platform.startswith(p) for p in self.platforms)
        )

    def describe(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "phase": self.phase,
            "domain": self.domain,
            "operation": self.operation.value,
            "targets": sorted(k.value for k in self.target_kinds),
            "isolation": self.isolation.value,
            "params": self.params,
            "supported_here": self.supports_platform(),
        }


class CheckRegistry:
    def __init__(self) -> None:
        self._checks: dict[str, CheckSpec] = {}

    def register(self, spec: CheckSpec) -> None:
        if spec.id in self._checks:
            raise ValueError(f"Comprobación duplicada: {spec.id}")
        if any(name in spec.id for name in FORBIDDEN_OPERATIONS):
            raise ValueError(f"'{spec.id}' corresponde a una operación prohibida")
        if spec.operation is OperationClass.INTRUSIVE:
            raise ValueError("Las comprobaciones intrusivas no están permitidas todavía")
        self._checks[spec.id] = spec

    def get(self, check_id: str) -> CheckSpec | None:
        return self._checks.get(check_id)

    def all(self) -> list[CheckSpec]:
        return sorted(self._checks.values(), key=lambda s: (s.phase, s.id))
