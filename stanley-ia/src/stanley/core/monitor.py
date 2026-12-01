"""Execution Monitor: estados, eventos, tiempos y cancelación de las misiones.

Registra tarea iniciada, módulo asignado, herramienta, estado, tiempo, resultado, errores,
reintentos y finalización. Rechaza transiciones de estado no permitidas.
"""

from __future__ import annotations

import threading
from typing import Any

from stanley.core.models import MISSION_TRANSITIONS, MissionStatus, PlanStep, StepStatus
from stanley.kernel.ids import utc_now


class TransitionError(RuntimeError):
    pass


class ExecutionMonitor:
    def __init__(self) -> None:
        self._cancel: set[str] = set()
        self._lock = threading.Lock()

    @staticmethod
    def event(
        mission: dict[str, Any], kind: str, detail: str, step: PlanStep | None = None, **extra: Any
    ) -> None:
        entry: dict[str, Any] = {"ts": utc_now().isoformat(), "event": kind, "detail": detail}
        if step is not None:
            entry.update(
                step=step.id,
                tool=step.tool,
                module=step.module,
                status=step.status.value,
                attempt=step.attempts,
            )
        entry.update(extra)
        mission["events"].append(entry)
        mission["updated_at"] = entry["ts"]

    def transition(self, mission: dict[str, Any], new: MissionStatus, reason: str) -> None:
        current = MissionStatus(mission["status"])
        if new is current:
            return
        if new not in MISSION_TRANSITIONS[current]:
            raise TransitionError(f"Transición no permitida: {current.value} → {new.value}")
        mission["status"] = new.value
        self.event(mission, "mission_status", f"{current.value} → {new.value}: {reason}")

    def step_status(
        self, mission: dict[str, Any], step: PlanStep, new: StepStatus, detail: str
    ) -> None:
        step.status = new
        now = utc_now().isoformat()
        if new is StepStatus.RUNNING and step.started_at is None:
            step.started_at = now
        if new in {
            StepStatus.COMPLETED,
            StepStatus.FAILED,
            StepStatus.CANCELLED,
            StepStatus.SKIPPED,
        }:
            step.finished_at = now
        self.event(mission, "step_status", detail, step)

    # --- cancelación ----------------------------------------------------------------------------
    def request_cancel(self, mission_id: str) -> None:
        with self._lock:
            self._cancel.add(mission_id)

    def cancel_requested(self, mission_id: str) -> bool:
        with self._lock:
            return mission_id in self._cancel

    def clear_cancel(self, mission_id: str) -> None:
        with self._lock:
            self._cancel.discard(mission_id)
