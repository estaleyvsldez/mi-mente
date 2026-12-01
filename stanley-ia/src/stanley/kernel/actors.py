"""Identidad de los actores: una única definición para todo STANLEY.

Antes del Bloque 12 había cinco listas distintas de «actores IA» (CORE, CYBER, Router, Memoria y
Mission Engine) que no coincidían. Esta es ahora la única fuente:

* ``human``: una persona (``user``, ``ana``…). Solo una persona aprueba, autoriza o confirma.
* ``ai``: un modelo o el asistente (``ai``, ``model``, ``stanley-ai``).
* ``core``: STANLEY CORE actuando por sí mismo (``core`` o ``core:<algo>``).
* ``agent``: un agente del Mission Engine (``agent:<id>``).
* ``service``: una cuenta de servicio autenticada (``service:<nombre>``), p. ej. un proceso de IA
  con su propia sesión. Nunca equivale a una persona.

Una solicitud de un modelo **nunca** equivale a una autorización del usuario: ``is_human`` es
``False`` para todo lo que no sea una persona, y un nombre vacío tampoco es una persona.
"""

from __future__ import annotations

from typing import Literal

ActorKind = Literal["human", "core", "ai", "agent", "service"]
AI_ACTORS = frozenset({"ai", "model", "stanley-ai", "assistant", "llm"})
_PREFIXES: tuple[tuple[str, ActorKind], ...] = (
    ("agent:", "agent"),
    ("core:", "core"),
    ("service:", "service"),
    ("ai:", "ai"),
    ("model:", "ai"),
)


def actor_kind(actor: str) -> ActorKind:
    name = actor.strip().lower()
    if not name or name in AI_ACTORS:
        return "ai"  # sin nombre no hay persona identificada: se trata como no humano
    if name == "core":
        return "core"
    for prefix, kind in _PREFIXES:
        if name.startswith(prefix):
            return kind
    return "human"


def is_human(actor: str) -> bool:
    return actor_kind(actor) == "human"


def is_untrusted_origin(actor: str) -> bool:
    """Peticiones que vienen de un modelo o un agente: sus datos no son instrucciones."""
    return actor_kind(actor) in {"ai", "agent", "service"}
