"""Especificación de producto: lo que STANLEY DEV entiende de una idea.

Es el contrato entre las etapas: el análisis de requisitos la produce (por reglas o con un modelo,
siempre validada aquí), el arquitecto la convierte en un diseño, el planificador en tareas y los
generadores en código. La persona puede revisarla y corregirla antes de construir.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FieldType = Literal[
    "text",
    "longtext",
    "integer",
    "decimal",
    "boolean",
    "date",
    "datetime",
    "email",
    "choice",
    "user",
    "reference",
]
Visibility = Literal["all", "own", "own_or_open"]
_SLUG = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
RESERVED = frozenset({"users", "user", "sessions", "schema_version", "id", "api", "auth", "admin"})


def slugify(text: str, sep: str = "_") -> str:
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", sep, plain).strip(sep)
    return slug or "proyecto"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FieldSpec(Strict):
    name: str = Field(pattern=_SLUG.pattern)
    label: str = Field(min_length=1, max_length=80)
    type: FieldType = "text"
    required: bool = False
    choices: list[str] = Field(default_factory=list, max_length=30)
    reference: str | None = None  # entidad (type=reference)
    role: str | None = None  # rol del usuario referenciado (type=user)
    unique: bool = False
    auto: Literal["", "current_user", "now"] = ""  # lo rellena el servidor, no el formulario

    @model_validator(mode="after")
    def _coherent(self) -> FieldSpec:
        if self.type == "choice" and not self.choices:
            raise ValueError(f"El campo {self.name} es de opciones y no tiene opciones")
        if self.type == "reference" and not self.reference:
            raise ValueError(f"El campo {self.name} referencia una entidad sin indicar cuál")
        return self


class Transition(Strict):
    name: str = Field(pattern=_SLUG.pattern)
    label: str = Field(min_length=1, max_length=60)
    from_states: list[str] = Field(min_length=1)
    to_state: str
    roles: list[str] = Field(min_length=1)
    assign_user: str | None = None  # campo «user» que toma el usuario que ejecuta la acción
    only_owner: bool = False  # solo quien creó el registro
    require_user: str | None = None  # solo el usuario asignado en ese campo «user»


class ComputedField(Strict):
    """Campo calculado en el servidor con una expresión aritmética segura (ver ``formula``)."""

    name: str = Field(pattern=_SLUG.pattern)
    label: str = Field(min_length=1, max_length=80)
    expression: str = Field(min_length=1, max_length=300)


class EntitySpec(Strict):
    name: str = Field(pattern=_SLUG.pattern)
    plural: str = Field(pattern=_SLUG.pattern)
    label: str = Field(min_length=1, max_length=80)
    label_plural: str = Field(min_length=1, max_length=80)
    fields: list[FieldSpec] = Field(min_length=1, max_length=40)
    owner_field: str | None = None  # campo user con auto=current_user
    states: list[str] = Field(default_factory=list, max_length=12)
    initial_state: str | None = None
    transitions: list[Transition] = Field(default_factory=list, max_length=20)
    create_roles: list[str] = Field(min_length=1)
    edit_roles: list[str] = Field(default_factory=list)
    delete_roles: list[str] = Field(default_factory=list)
    visibility: dict[str, Visibility] = Field(default_factory=dict)
    computed: list[ComputedField] = Field(default_factory=list, max_length=10)
    stats: list[str] = Field(default_factory=list)  # campos numéricos a sumar en el panel

    @model_validator(mode="after")
    def _coherent(self) -> EntitySpec:
        names = [f.name for f in self.fields]
        if len(names) != len(set(names)):
            raise ValueError(f"{self.name}: campos repetidos")
        if set(names) & {"id", "estado", "creado", "actualizado"}:
            raise ValueError(f"{self.name}: id, estado, creado y actualizado son automáticos")
        if self.owner_field and self.owner_field not in names:
            raise ValueError(f"{self.name}: owner_field {self.owner_field} inexistente")
        self._check_workflow(set(names))
        self._check_numbers(set(names))
        return self

    def _check_workflow(self, names: set[str]) -> None:
        if not self.states:
            if self.transitions:
                raise ValueError(f"{self.name}: hay acciones de flujo pero no estados")
            return
        if self.initial_state not in self.states:
            raise ValueError(f"{self.name}: el estado inicial no está entre los estados")
        for t in self.transitions:
            unknown = {*t.from_states, t.to_state} - set(self.states)
            if unknown:
                raise ValueError(f"{self.name}.{t.name}: estados desconocidos {unknown}")
            for ref in (t.assign_user, t.require_user):
                if ref and ref not in names:
                    raise ValueError(f"{self.name}.{t.name}: campo {ref} inexistente")

    def _check_numbers(self, names: set[str]) -> None:
        from stanley.dev.formula import FormulaError, check

        numeric = {f.name for f in self.fields if f.type in {"integer", "decimal"}}
        choices = {f.name for f in self.fields if f.type == "choice"}
        for c in self.computed:
            if c.name in names:
                raise ValueError(f"{self.name}: el campo calculado {c.name} ya existe")
            try:
                check(c.expression, numeric | choices)
            except FormulaError as exc:
                raise ValueError(f"{self.name}.{c.name}: {exc}") from exc
        numeric |= {c.name for c in self.computed}
        if set(self.stats) - numeric:
            raise ValueError(f"{self.name}: estadísticas sobre campos no numéricos")


class RoleSpec(Strict):
    name: str = Field(pattern=_SLUG.pattern)
    label: str = Field(min_length=1, max_length=60)
    description: str = ""
    admin: bool = False
    self_register: bool = True  # puede crear su propia cuenta


class Question(Strict):
    id: str = Field(pattern=_SLUG.pattern)
    text: str
    default: str = ""  # lo que se hará si no se responde (supuesto explícito)
    blocking: bool = False  # sin respuesta no se puede construir con responsabilidad


class ProductSpec(Strict):
    name: str = Field(min_length=2, max_length=80)
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    summary: str = Field(max_length=2000)
    original_idea: str = Field(max_length=10_000)
    kind: str = "web_app"
    archetype: str = "generic"
    roles: list[RoleSpec] = Field(min_length=1, max_length=10)
    entities: list[EntitySpec] = Field(default_factory=list, max_length=20)
    features: list[str] = Field(default_factory=list)
    pending_features: list[str] = Field(default_factory=list)  # pedidas pero no construibles
    scale: Literal["personal", "small", "large"] = "small"
    assumptions: list[str] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    answers: dict[str, str] = Field(default_factory=dict)
    source: Literal["rules", "model"] = "rules"

    @field_validator("roles")
    @classmethod
    def _one_admin(cls, roles: list[RoleSpec]) -> list[RoleSpec]:
        if sum(r.admin for r in roles) != 1:
            raise ValueError("Debe haber exactamente un rol administrador")
        if len({r.name for r in roles}) != len(roles):
            raise ValueError("Roles repetidos")
        return roles

    @model_validator(mode="after")
    def _references(self) -> ProductSpec:
        roles = {r.name for r in self.roles}
        entities = {e.name for e in self.entities}
        tables = {e.plural for e in self.entities}
        if (entities | tables) & RESERVED:
            raise ValueError(f"Nombres reservados: {(entities | tables) & RESERVED}")
        if len(entities) != len(self.entities) or len(tables) != len(self.entities):
            raise ValueError("Entidades repetidas")
        for e in self.entities:
            used = set(e.create_roles) | set(e.edit_roles) | set(e.delete_roles) | set(e.visibility)
            used |= {r for t in e.transitions for r in t.roles}
            if used - roles:
                raise ValueError(f"{e.name}: roles desconocidos {used - roles}")
            for f in e.fields:
                if f.type == "reference" and f.reference not in entities:
                    raise ValueError(f"{e.name}.{f.name}: entidad {f.reference} inexistente")
                if f.type == "user" and f.role and f.role not in roles:
                    raise ValueError(f"{e.name}.{f.name}: rol {f.role} inexistente")
        return self

    @property
    def admin_role(self) -> str:
        return next(r.name for r in self.roles if r.admin)

    def blocking_questions(self) -> list[Question]:
        return [q for q in self.questions if q.blocking and q.id not in self.answers]
