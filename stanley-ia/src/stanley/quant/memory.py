"""Quant Memory: lo que el laboratorio recuerda, con referencias para **reproducirlo**.

Se guarda en STANLEY MEMORY (Bloque 9), en el ámbito del proyecto «STANLEY QUANT»:
- hipótesis, estrategias y parámetros;
- backtests, walk-forward, estudios y conclusiones;
- decisiones y errores detectados.

Cada recuerdo incluye la ejecución (id), los conjuntos de datos (id y SHA-256), la huella de la
especificación y la versión de STANLEY.
"""

from __future__ import annotations

import logging
from typing import Any

from stanley.memory import MemoryEngine
from stanley.memory.schemas import MemoryCreate

logger = logging.getLogger("stanley.quant")
ACTOR = "core:quant"
KINDS = {
    "hipotesis": 4,
    "estrategia": 4,
    "backtest": 4,
    "experimento": 4,
    "conclusion": 5,
    "decision": 5,
    "error": 4,
}


class QuantMemory:
    def __init__(self, engine: MemoryEngine | None, project_id: str | None) -> None:
        self.engine = engine
        self.project_id = project_id

    @property
    def available(self) -> bool:
        return self.engine is not None and self.project_id is not None

    def remember(self, kind: str, title: str, content: str, refs: dict[str, Any]) -> str | None:
        if not self.available:
            return None
        assert self.engine is not None  # noqa: S101
        lines = [content, "", "Referencias para reproducir:"]
        lines += [f"- {k}: {v}" for k, v in refs.items()]
        try:
            stored = self.engine.store(
                MemoryCreate(
                    content="\n".join(lines)[:9_000],
                    scope="project",
                    title=title[:200],
                    project_id=self.project_id,
                    importance=KINDS.get(kind, 3),
                    tags=["quant", kind],
                    source_type="core",
                    source_ref="stanley-quant",
                ),
                actor=ACTOR,
            )
        except Exception as exc:  # la memoria nunca bloquea el laboratorio
            logger.warning("No se pudo guardar en la memoria de QUANT: %s", exc)
            return None
        memory = stored.get("memory") or {}
        return str(memory["id"]) if memory.get("id") else None

    def recall(self) -> dict[str, Any]:
        if not self.available:
            return {"available": False, "memories": []}
        assert self.engine is not None  # noqa: S101
        assert self.project_id is not None  # noqa: S101
        try:
            data = self.engine.project_memory(self.project_id, actor=ACTOR)
        except Exception as exc:
            return {"available": True, "error": str(exc), "memories": []}
        items = [m for group in (data.get("memories") or {}).values() for m in group]
        return {
            "available": True,
            "memories": [
                {
                    "kind": next((t for t in m.get("tags", []) if t in KINDS), m.get("kind")),
                    "title": m.get("title"),
                    "content": str(m.get("content", ""))[:1500],
                    "created_at": m.get("created_at"),
                }
                for m in items
                if "quant" in m.get("tags", [])
            ],
        }
