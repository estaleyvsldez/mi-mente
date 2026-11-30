"""Capacidades reales de cada lenguaje en esta máquina, a partir de la detección."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from stanley.catalog import Catalog
from stanley.languages.spec import LanguageSpec
from stanley.tools.discovery import ToolStatus
from stanley.tools.spec import ToolRole


class LanguageState(StrEnum):
    COMPLETE = "completo"
    PARTIAL = "parcial"
    UNAVAILABLE = "sin herramienta"


@dataclass(frozen=True)
class LanguageCapability:
    language: LanguageSpec
    state: LanguageState
    roles: dict[ToolRole, list[str]]
    """Para cada rol esperado, las herramientas disponibles que lo cubren."""

    @property
    def missing_roles(self) -> list[ToolRole]:
        return sorted(role for role, tools in self.roles.items() if not tools)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.language.id,
            "name": self.language.name,
            "tier": self.language.tier.value,
            "state": self.state.value,
            "roles": {role.value: tools for role, tools in sorted(self.roles.items())},
            "missing_roles": [role.value for role in self.missing_roles],
        }


def assess(catalog: Catalog, statuses: Mapping[str, ToolStatus]) -> list[LanguageCapability]:
    result: list[LanguageCapability] = []
    for language in catalog.languages():
        roles: dict[ToolRole, list[str]] = {role: [] for role in language.expected_roles}
        for spec in catalog.tools_for(language.id):
            status = statuses.get(spec.id)
            if status is None or not status.available:
                continue
            for role in spec.roles & language.expected_roles:
                roles[role].append(spec.id)
        if any(not roles[role] for role in language.essential_roles):
            state = LanguageState.UNAVAILABLE
        elif all(roles.values()):
            state = LanguageState.COMPLETE
        else:
            state = LanguageState.PARTIAL
        result.append(LanguageCapability(language, state, roles))
    return result
