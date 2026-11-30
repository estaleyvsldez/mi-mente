"""SQL — nivel A (motor SQLite integrado en Python; cliente PostgreSQL si existe)."""

from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole as R
from stanley.tools.spec import ToolSpec, py_module, tool

TOOLS: tuple[ToolSpec, ...] = (
    py_module(
        "sqlite",
        "SQLite (módulo sqlite3)",
        {R.INTERPRETER},
        "sqlite3",
        version_attr="sqlite_version",
    ),
    tool("psql", "Cliente PostgreSQL (psql)", {R.INTERPRETER}, "psql"),
    py_module("sqlfluff", "SQLFluff", {R.LINTER, R.FORMATTER}, "sqlfluff"),
)

LANGUAGES: tuple[LanguageSpec, ...] = (
    LanguageSpec(
        id="sql",
        name="SQL",
        tier=Tier.A,
        extensions=(".sql",),
        tools=("sqlite", "psql", "sqlfluff"),
        essential_roles=frozenset({R.INTERPRETER}),
        expected_roles=frozenset({R.INTERPRETER, R.LINTER, R.FORMATTER}),
        tree_sitter="sql",
        description="Consultas, diseño y optimización de bases de datos",
    ),
)
