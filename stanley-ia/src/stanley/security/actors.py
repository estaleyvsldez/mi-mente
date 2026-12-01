"""Identidad de los actores (definida en :mod:`stanley.kernel.actors`, la capa base, para que
todos los módulos la usen sin dependencias circulares)."""

from stanley.kernel.actors import AI_ACTORS, ActorKind, actor_kind, is_human, is_untrusted_origin

__all__ = ["AI_ACTORS", "ActorKind", "actor_kind", "is_human", "is_untrusted_origin"]
