"""Context Manager: organiza la información que necesita cada misión.

El contexto es **temporal** (vive en memoria del proceso y se reconstruye para cada misión). No es
memoria persistente: la memoria a largo plazo será STANLEY MEMORY, que todavía no existe; si se
registra en el futuro, el contexto incluirá lo que devuelva (``recall``).
"""

from __future__ import annotations

import threading
from collections import defaultdict, deque
from typing import Any

from stanley.contracts import MemorySystem, ModuleRegistry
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

    def _memory(self, instruction: str) -> dict[str, Any]:
        memory = self.modules.get("memory")
        if not isinstance(memory, MemorySystem):
            return {
                "available": False,
                "note": "STANLEY MEMORY no está implementado: sin recuerdos",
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
            "memory": self._memory(instruction),
            "kind": "temporal (no persistente)",
        }
