from __future__ import annotations

import pytest

from stanley.catalog import Catalog, CatalogError
from stanley.languages import LanguageSpec, Tier, builtin
from stanley.tools import ToolRole, ToolSpec, tool

REQUESTED = {
    # Nivel 1
    "python",
    "javascript",
    "typescript",
    "sql",
    # Nivel 2
    "java",
    "cpp",
    "c",
    "csharp",
    "go",
    "rust",
    # Nivel 3
    "kotlin",
    "swift",
    "php",
    "r",
    "bash",
    "powershell",
}


@pytest.fixture
def catalog() -> Catalog:
    c = Catalog()
    builtin.register(c)
    return c


def test_all_requested_languages_registered(catalog: Catalog) -> None:
    assert {lang.id for lang in catalog.languages()} == REQUESTED


def test_builtin_catalog_is_consistent(catalog: Catalog) -> None:
    assert catalog.problems() == []


def test_tiers_match_plan(catalog: Catalog) -> None:
    tier_a = {lang.id for lang in catalog.languages() if lang.tier is Tier.A}
    assert tier_a == {"python", "javascript", "typescript", "sql"}


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/app/main.py", ["python"]),
        ("web/App.TSX", ["typescript"]),
        ("lib/util.h", ["c", "cpp"]),
        ("scripts/deploy.ps1", ["powershell"]),
        ("analysis/model.R", ["r"]),
        ("Cargo.toml", ["rust"]),
        ("README.md", []),
    ],
)
def test_languages_for_path(catalog: Catalog, path: str, expected: list[str]) -> None:
    assert sorted(lang.id for lang in catalog.languages_for_path(path)) == expected


def test_duplicates_rejected_unless_replace(catalog: Catalog) -> None:
    with pytest.raises(CatalogError):
        catalog.add_tool(tool("git", "otro git", {ToolRole.VCS}, "git"))
    catalog.add_tool(tool("git", "git alternativo", {ToolRole.VCS}, "git"), replace=True)
    assert catalog.tool("git").name == "git alternativo"


def test_unknown_lookups_raise(catalog: Catalog) -> None:
    with pytest.raises(CatalogError):
        catalog.language("cobol")
    with pytest.raises(CatalogError):
        catalog.tool("no-existe")


def test_problems_detects_broken_reference() -> None:
    c = Catalog()
    c.add_language(
        LanguageSpec(
            "demo",
            "Demo",
            Tier.C,
            (".demo",),
            ("fantasma",),
            frozenset({ToolRole.COMPILER}),
            frozenset({ToolRole.COMPILER}),
        )
    )
    problems = c.problems()
    assert any("fantasma" in p for p in problems)
    assert any("compiler" in p for p in problems)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"id": "Mal Id", "executables": ("x",)},
        {"id": "ok", "executables": ()},
        {"id": "ok", "executables": ("x",), "python_module": "x"},
        {"id": "ok", "executables": ("x",), "roles": frozenset()},
    ],
)
def test_invalid_tool_specs(kwargs: dict[str, object]) -> None:
    base: dict[str, object] = {"name": "n", "roles": frozenset({ToolRole.LINTER})}
    base.update(kwargs)
    with pytest.raises(ValueError, match=r"(inválido|debe)"):
        ToolSpec(**base)  # type: ignore[arg-type]


def test_invalid_language_specs() -> None:
    roles = frozenset({ToolRole.COMPILER})
    with pytest.raises(ValueError, match="Extensión inválida"):
        LanguageSpec("x", "X", Tier.C, ("py",), (), roles, roles)  # extensión sin punto
    with pytest.raises(ValueError, match="esenciales"):
        LanguageSpec("x", "X", Tier.C, (".x",), (), roles, frozenset())  # esencial ⊄ esperado
