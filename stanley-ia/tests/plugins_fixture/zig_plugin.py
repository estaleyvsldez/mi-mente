"""Plugin de ejemplo FUERA del paquete stanley: añade Zig sin tocar el núcleo."""

from stanley.catalog import Catalog
from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole, tool


def register(catalog: Catalog) -> None:
    catalog.add_tool(tool("zig", "Zig", {ToolRole.COMPILER, ToolRole.BUILD}, "zig"))
    catalog.add_language(
        LanguageSpec(
            id="zig",
            name="Zig",
            tier=Tier.C,
            extensions=(".zig",),
            tools=("zig",),
            essential_roles=frozenset({ToolRole.COMPILER}),
            expected_roles=frozenset({ToolRole.COMPILER, ToolRole.BUILD}),
        )
    )


def broken(catalog: Catalog) -> None:
    raise RuntimeError("plugin defectuoso a propósito")
