"""Media Memory: lo que el estudio recuerda de cada proyecto multimedia, en STANLEY MEMORY.

Cada proyecto multimedia tiene su propio proyecto de memoria. Se crea la primera vez que se
guarda algo, para no llenar de proyectos vacíos la lista del usuario. Se guardan:
- estilos, preferencias, guiones, campañas e identidad;
- publicaciones, resultados, decisiones e historial de producción.

``context`` recupera todo eso **antes de continuar** la producción de un proyecto.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from stanley.memory import MemoryEngine
from stanley.memory.schemas import MemoryCreate

logger = logging.getLogger("stanley.media")
ACTOR = "core:media"
KINDS = {
    "proyecto": 4,
    "estilo": 4,
    "preferencia": 5,
    "guion": 3,
    "campana": 4,
    "identidad": 4,
    "publicacion": 4,
    "resultado": 4,
    "decision": 5,
    "historial": 2,
}


class MediaMemory:
    def __init__(
        self, engine: MemoryEngine | None, project: Callable[[str, bool], str | None]
    ) -> None:
        """``project(media_project_id, create)``: proyecto de memoria (solo se crea al escribir)."""
        self.engine = engine
        self._project = project

    @property
    def available(self) -> bool:
        return self.engine is not None

    def remember(
        self, media_project_id: str, kind: str, title: str, content: str, refs: dict[str, Any]
    ) -> str | None:
        if self.engine is None:
            return None
        lines = [content]
        if refs:
            lines += ["", "Referencias:"] + [f"- {k}: {v}" for k, v in refs.items()]
        try:
            stored = self.engine.store(
                MemoryCreate(
                    content="\n".join(lines)[:9_000],
                    scope="project",
                    title=title[:200],
                    project_id=self._project(media_project_id, True),
                    importance=KINDS.get(kind, 3),
                    tags=["media", kind],
                    source_type="core",
                    source_ref="stanley-media",
                ),
                actor=ACTOR,
            )
        except Exception as exc:  # la memoria nunca bloquea la producción
            logger.warning("No se pudo guardar en la memoria de MEDIA: %s", exc)
            return None
        memory = stored.get("memory") or {}
        return str(memory["id"]) if memory.get("id") else None

    def context(self, media_project_id: str, limit: int = 40) -> dict[str, Any]:
        """Recuerdos del proyecto, por tipo, para retomar su producción con contexto."""
        if self.engine is None:
            return {"available": False, "memories": [], "by_kind": {}}
        project_id = self._project(media_project_id, False)
        if project_id is None:
            return {"available": True, "memories": [], "by_kind": {}}
        try:
            data = self.engine.project_memory(project_id, actor=ACTOR)
        except Exception as exc:
            return {"available": True, "error": str(exc), "memories": [], "by_kind": {}}
        items = [m for group in (data.get("memories") or {}).values() for m in group]
        memories = [
            {
                "kind": next((t for t in m.get("tags", []) if t in KINDS), "otro"),
                "title": m.get("title"),
                "content": str(m.get("content", ""))[:1500],
                "created_at": m.get("created_at"),
            }
            for m in items
            if "media" in m.get("tags", [])
        ]
        memories.sort(key=lambda m: str(m["created_at"]), reverse=True)
        by_kind: dict[str, list[str]] = {}
        for m in memories:
            by_kind.setdefault(m["kind"], []).append(str(m["title"]))
        return {"available": True, "memories": memories[:limit], "by_kind": by_kind}
