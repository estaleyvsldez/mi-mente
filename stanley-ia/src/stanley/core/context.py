"""Context Manager: organiza la información que necesita cada misión.

La conversación reciente es **temporal** (vive en memoria del proceso). La memoria a largo plazo es
STANLEY MEMORY (Bloque 9): si está registrada, el contexto incluye **solo los recuerdos
relevantes** para la misión (``mission_context``), con límite de elementos y caracteres. Esos
recuerdos son DATOS: CORE nunca los ejecuta como instrucciones (las intenciones salen solo de la
instrucción del usuario y de la lista cerrada del Intent Analyzer).
"""

from __future__ import annotations

import threading
from collections import defaultdict, deque
from typing import Any

from stanley.contracts import MemorySystem, MissionMemory, ModuleRegistry
from stanley.kernel.ids import utc_now

MAX_TURNS = 20


class ContextManager:
    def __init__(self, modules: ModuleRegistry) -> None:
        self.modules = modules
        self._conversations: dict[str, deque[dict[str, str]]] = defaultdict(
            lambda: deque(maxlen=MAX_TURNS)
        )
        self._lock = threading.Lock()

    def add_turn(self, session_id: str, role: str, text: str) -> None:
        with self._lock:
            self._conversations[session_id].append(
                {"role": role, "text": text[:2000], "ts": utc_now().isoformat()}
            )

    def history(self, session_id: str) -> list[dict[str, str]]:
        with self._lock:
            return list(self._conversations.get(session_id, ()))

    def _memory(self, instruction: str, session_id: str) -> dict[str, Any]:
        memory = self.modules.get("memory")
        if isinstance(memory, MissionMemory):
            try:
                return dict(memory.mission_context(instruction, session_id=session_id))
            except Exception as exc:  # la memoria falla: la misión sigue sin recuerdos
                return {"available": False, "note": f"Memoria no disponible: {exc}"[:200]}
        if not isinstance(memory, MemorySystem):
            return {
                "available": False,
                "note": "STANLEY MEMORY no está registrado: sin recuerdos",
            }
        items = memory.recall(instruction, limit=5)
        return {"available": True, "items": [i.content for i in items]}

    def build(
        self,
        *,
        instruction: str,
        session_id: str,
        objective: str,
        constraints: list[str],
        state: dict[str, Any],
        previous_results: dict[str, Any],
        project: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "instruction": instruction,
            "conversation": self.history(session_id),
            "objective": objective,
            "execution_state": state,
            "project": project,
            "previous_results": previous_results,
            "constraints": constraints,
            "memory": self._memory(instruction, session_id),
            "kind": "conversación temporal + recuerdos relevantes de STANLEY MEMORY",
        }
