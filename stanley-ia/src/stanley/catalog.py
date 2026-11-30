"""Catálogo de lenguajes y herramientas.

El núcleo no conoce ningún lenguaje concreto: todo lo que hay en el catálogo se registra desde
``stanley.languages.builtin`` o desde *plugins* externos (ver :mod:`stanley.plugins`).
"""

from __future__ import annotations

from pathlib import PurePath

from stanley.languages.spec import LanguageSpec
from stanley.tools.spec import ToolRole, ToolSpec


class CatalogError(ValueError):
    """Registro inválido (identificador duplicado, referencia rota, etc.)."""


class Catalog:
    def __init__(self) -> None:
        self._languages: dict[str, LanguageSpec] = {}
        self._tools: dict[str, ToolSpec] = {}

    # --- registro -----------------------------------------------------------------------------
    def add_tool(self, spec: ToolSpec, *, replace: bool = False) -> None:
        if spec.id in self._tools and not replace:
            raise CatalogError(f"Herramienta duplicada: {spec.id!r} (usa replace=True)")
        self._tools[spec.id] = spec

    def add_language(self, spec: LanguageSpec, *, replace: bool = False) -> None:
        if spec.id in self._languages and not replace:
            raise CatalogError(f"Lenguaje duplicado: {spec.id!r} (usa replace=True)")
        self._languages[spec.id] = spec

    # --- consulta -----------------------------------------------------------------------------
    def tool(self, tool_id: str) -> ToolSpec:
        try:
            return self._tools[tool_id]
        except KeyError:
            raise CatalogError(f"Herramienta desconocida: {tool_id!r}") from None

    def language(self, language_id: str) -> LanguageSpec:
        try:
            return self._languages[language_id]
        except KeyError:
            raise CatalogError(f"Lenguaje desconocido: {language_id!r}") from None

    def tools(self) -> list[ToolSpec]:
        return sorted(self._tools.values(), key=lambda t: t.id)

    def languages(self) -> list[LanguageSpec]:
        return sorted(self._languages.values(), key=lambda lang: (lang.tier, lang.id))

    def tools_for(self, language_id: str) -> list[ToolSpec]:
        return [self.tool(tool_id) for tool_id in self.language(language_id).tools]

    def languages_for_path(self, path: str | PurePath) -> list[LanguageSpec]:
        """Lenguajes candidatos para un archivo (``.h`` puede ser C o C++)."""
        pure = PurePath(path)
        name = pure.name
        suffix = pure.suffix.lower()
        return [
            lang
            for lang in self.languages()
            if name in lang.filenames or (suffix and suffix in lang.extensions)
        ]

    # --- validación ---------------------------------------------------------------------------
    def problems(self) -> list[str]:
        """Inconsistencias del catálogo. Una lista vacía significa catálogo válido."""
        found: list[str] = []
        for lang in self.languages():
            covered: set[ToolRole] = set()
            for tool_id in lang.tools:
                spec = self._tools.get(tool_id)
                if spec is None:
                    found.append(f"{lang.id}: referencia a herramienta inexistente {tool_id!r}")
                else:
                    covered |= spec.roles
            for role in sorted(lang.expected_roles - covered):
                found.append(f"{lang.id}: ninguna herramienta declarada cubre el rol {role}")
        return found
