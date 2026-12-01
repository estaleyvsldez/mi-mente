"""Project Memory: lo que STANLEY DEV recuerda de cada proyecto (con STANLEY MEMORY, Bloque 9).

Por proyecto (memoria de ámbito «project», enlazada al proyecto del backend):

* requisitos originales;
* arquitectura y decisiones técnicas;
* lenguajes, dependencias y estructura de archivos;
* problemas encontrados y soluciones aplicadas;
* tareas pendientes y progreso.

Antes de modificar un proyecto, :meth:`ProjectMemory.recall` recupera ese contexto.
"""

from __future__ import annotations

import logging
from typing import Any

from stanley.memory import MemoryEngine
from stanley.memory.schemas import MemoryCreate

logger = logging.getLogger("stanley.dev")
ACTOR = "core:dev"
KINDS = {
    "requisitos": 5,
    "arquitectura": 5,
    "decision": 4,
    "tecnologia": 4,
    "estructura": 3,
    "problema": 4,
    "solucion": 4,
    "pendiente": 3,
    "progreso": 2,
}


class ProjectMemory:
    def __init__(self, engine: MemoryEngine | None) -> None:
        self.engine = engine

    @property
    def available(self) -> bool:
        return self.engine is not None

    def remember(self, project_id: str, kind: str, title: str, content: str) -> str | None:
        if self.engine is None:
            return None
        try:
            stored = self.engine.store(
                MemoryCreate(
                    content=content[:9_000],
                    scope="project",
                    title=title[:200],
                    project_id=project_id,
                    importance=KINDS.get(kind, 3),
                    tags=["dev", kind],
                    source_type="core",
                    source_ref="stanley-dev",
                ),
                actor=ACTOR,
            )
        except Exception as exc:  # la memoria nunca debe impedir que el proyecto avance
            logger.warning("No se pudo guardar en la memoria del proyecto: %s", exc)
            return None
        memory = stored.get("memory") or {}
        return str(memory.get("id")) if memory.get("id") else None

    def recall(self, project_id: str) -> dict[str, Any]:
        """Contexto del proyecto antes de modificarlo."""
        if self.engine is None:
            return {"available": False, "memories": []}
        try:
            data = self.engine.project_memory(project_id, actor=ACTOR)
        except Exception as exc:
            return {"available": True, "error": str(exc), "memories": []}
        grouped = data.get("memories") or {}  # agrupadas por tipo (kind) en MEMORY
        memories = [
            {
                "kind": next((t for t in m.get("tags", []) if t in KINDS), m.get("kind")),
                "title": m.get("title"),
                "content": str(m.get("content", ""))[:600],
            }
            for group in grouped.values()
            for m in group
            if "dev" in m.get("tags", [])
        ]
        return {
            "available": True,
            "memories": memories,
            "pending_tasks": data.get("pending_tasks", []),
        }
