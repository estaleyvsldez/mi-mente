"""Descripción del dominio: entidades, campos, flujos de estado y migraciones."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

Record = dict[str, Any]


@dataclass(frozen=True)
class Campo:
    name: str
    label: str
    type: str  # text, longtext, integer, decimal, boolean, date, datetime, email, choice, user…
    required: bool = False
    choices: tuple[str, ...] = ()
    reference: str | None = None
    role: str | None = None
    unique: bool = False
    auto: str = ""  # "", current_user, now


@dataclass(frozen=True)
class Transicion:
    name: str
    label: str
    from_states: tuple[str, ...]
    to_state: str
    roles: tuple[str, ...]
    assign_user: str | None = None
    only_owner: bool = False
    require_user: str | None = None


@dataclass(frozen=True)
class Entidad:
    name: str
    plural: str
    label: str
    label_plural: str
    fields: tuple[Campo, ...]
    create_roles: tuple[str, ...]
    edit_roles: tuple[str, ...] = ()
    delete_roles: tuple[str, ...] = ()
    visibility: dict[str, str] = field(default_factory=dict)
    owner_field: str | None = None
    states: tuple[str, ...] = ()
    initial_state: str | None = None
    transitions: tuple[Transicion, ...] = ()
    computed: dict[str, tuple[str, Callable[[Record], float | None]]] = field(default_factory=dict)
    stats: tuple[str, ...] = ()

    def campo(self, name: str) -> Campo | None:
        return next((f for f in self.fields if f.name == name), None)

    def transicion(self, name: str) -> Transicion | None:
        return next((t for t in self.transitions if t.name == name), None)


@dataclass(frozen=True)
class Rol:
    name: str
    label: str
    admin: bool = False
    self_register: bool = True


@dataclass(frozen=True)
class Migracion:
    version: int
    description: str
    statements: tuple[str, ...]
    destructive: bool = False


@dataclass(frozen=True)
class Dominio:
    name: str
    roles: tuple[Rol, ...]
    entities: tuple[Entidad, ...]
    migrations: tuple[Migracion, ...]

    @property
    def admin_role(self) -> str:
        return next(r.name for r in self.roles if r.admin)

    def rol(self, name: str) -> Rol | None:
        return next((r for r in self.roles if r.name == name), None)

    def entidad(self, plural: str) -> Entidad | None:
        return next((e for e in self.entities if e.plural == plural), None)


def signo(value: object, option: str) -> float:
    """1 si ``value`` es ``option``; -1 si no (p. ej. compra frente a venta)."""
    return 1.0 if value == option else -1.0


def calcular(expression: Callable[[Record], float], record: Record) -> float | None:
    """Evalúa un campo calculado; ``None`` si falta algún dato (nunca se inventa un 0)."""
    try:
        return round(expression(record), 6)
    except (TypeError, KeyError, ZeroDivisionError):
        return None
