"""Descripción declarativa de un lenguaje (``LanguageSpec``)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from stanley.tools.spec import ToolRole

_ID = re.compile(r"^[a-z][a-z0-9_+#-]{0,30}$")


class Tier(StrEnum):
    """Nivel de soporte objetivo (plan del Bloque 3)."""

    A = "A"  # completo: estructura, diagnósticos, formato, ejecución y pruebas
    B = "B"  # estructural + ejecución si la herramienta está instalada
    C = "C"  # registrado: detección y estructura; ejecución solo con toolchain


@dataclass(frozen=True)
class LanguageSpec:
    id: str
    name: str
    tier: Tier
    extensions: tuple[str, ...]
    tools: tuple[str, ...]
    essential_roles: frozenset[ToolRole]
    """Roles sin los cuales el lenguaje no puede ejecutarse ni compilarse."""
    expected_roles: frozenset[ToolRole]
    """Roles que debe cubrir para considerarse con soporte completo."""
    filenames: tuple[str, ...] = ()
    tree_sitter: str | None = None
    """Nombre de la gramática tree-sitter (se usará y verificará en la etapa E3)."""
    description: str = ""

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.id):
            raise ValueError(f"Identificador de lenguaje inválido: {self.id!r}")
        for ext in self.extensions:
            if not ext.startswith(".") or ext != ext.lower():
                raise ValueError(
                    f"Extensión inválida en {self.id!r}: {ext!r} (minúsculas, con '.')"
                )
        if not self.essential_roles <= self.expected_roles:
            raise ValueError(f"En {self.id!r} los roles esenciales deben estar en los esperados")
