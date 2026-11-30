"""Lenguajes y herramientas incluidos de serie.

Cada módulo de este paquete exporta ``TOOLS`` y ``LANGUAGES``. Para añadir un lenguaje de serie
basta con crear un módulo nuevo y añadirlo a ``_MODULES``; para añadirlo sin tocar STANLEY, usa
un plugin (ver ``docs/dev/nuevo-lenguaje.md``).
"""

from __future__ import annotations

from types import ModuleType

from stanley.catalog import Catalog
from stanley.languages.builtin import (
    common,
    managed,
    native,
    python,
    scripting,
    sql,
    systems,
    web,
)

_MODULES: tuple[ModuleType, ...] = (python, web, sql, native, managed, systems, scripting, common)


def register(catalog: Catalog) -> None:
    for module in _MODULES:
        for tool_spec in module.TOOLS:
            catalog.add_tool(tool_spec)
    for module in _MODULES:
        for language in module.LANGUAGES:
            catalog.add_language(language)
