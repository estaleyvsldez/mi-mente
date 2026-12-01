"""Permisos de acceso a la memoria.

* **Persona** (``user`` o un nombre): leer, escribir, modificar y eliminar todo.
* **``core``** (STANLEY CORE): leer todo salvo lo sensible; escribir memoria episódica,
  semántica y de proyectos, y personal solo si el origen es lo que dijo el usuario; modificar lo
  que escribió; nunca eliminar.
* **``ai`` / ``model``**: solo leer memoria semántica y de proyectos no sensible.
* **``agent:<nombre>``**: lo mismo, y solo si el agente está en ``authorized_agents``.

Separación: los datos personales nunca se comparten con modelos ni agentes.
"""

from __future__ import annotations

from typing import Literal

AI_ACTORS = frozenset({"ai", "model", "stanley-ai"})
ActorKind = Literal["human", "core", "ai", "agent"]


class MemoryPermissionError(PermissionError):
    pass


def kind_of(actor: str) -> ActorKind:
    name = actor.strip().lower()
    if name in AI_ACTORS:
        return "ai"
    if name == "core" or name.startswith("core:"):
        return "core"
    if name.startswith("agent:"):
        return "agent"
    return "human"


def readable_scopes(actor: str, authorized_agents: list[str]) -> tuple[set[str], bool]:
    """Ámbitos que puede leer y si puede ver recuerdos sensibles."""
    kind = kind_of(actor)
    if kind == "human":
        return {"personal", "episodic", "semantic", "project"}, True
    if kind == "core":
        return {"personal", "episodic", "semantic", "project"}, False
    if kind == "agent" and actor.split(":", 1)[1] not in authorized_agents:
        raise MemoryPermissionError(f"El agente '{actor}' no está autorizado a leer la memoria")
    return {"semantic", "project"}, False


def check_write(actor: str, scope: str, source_type: str) -> None:
    kind = kind_of(actor)
    if kind in {"ai", "agent"}:
        raise MemoryPermissionError(f"'{actor}' no puede guardar recuerdos")
    if kind == "core" and scope == "personal" and source_type != "user":
        raise MemoryPermissionError(
            "CORE solo guarda memoria personal cuando la dice el usuario (origen 'user')"
        )


def check_modify(actor: str, created_by: str) -> None:
    kind = kind_of(actor)
    if kind == "human":
        return
    if kind == "core" and kind_of(created_by) == "core":
        return
    raise MemoryPermissionError(f"'{actor}' no puede modificar este recuerdo")


def check_delete(actor: str) -> None:
    if kind_of(actor) != "human":
        raise MemoryPermissionError("Solo una persona puede eliminar recuerdos")
