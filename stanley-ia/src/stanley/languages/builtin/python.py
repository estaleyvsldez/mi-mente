"""Python — nivel A."""

from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole as R
from stanley.tools.spec import ToolSpec, py_module, tool

TOOLS: tuple[ToolSpec, ...] = (
    tool("python", "CPython", {R.INTERPRETER}, "python3", "python", "py"),
    tool("ruff", "Ruff", {R.LINTER, R.FORMATTER}, "ruff"),
    tool("mypy", "mypy", {R.TYPE_CHECKER}, "mypy"),
    tool("pyright", "Pyright", {R.TYPE_CHECKER}, "pyright"),
    tool(
        "pyright-langserver",
        "Pyright LSP",
        {R.LANGUAGE_SERVER},
        "pyright-langserver",
        version_args=(),
    ),
    py_module("pytest", "pytest", {R.TEST_RUNNER}, "pytest"),
    py_module("pip", "pip", {R.PACKAGE_MANAGER}, "pip"),
    tool("uv", "uv", {R.PACKAGE_MANAGER}, "uv"),
    py_module("pdb", "pdb (biblioteca estándar)", {R.DEBUGGER}, "pdb"),
)

LANGUAGES: tuple[LanguageSpec, ...] = (
    LanguageSpec(
        id="python",
        name="Python",
        tier=Tier.A,
        extensions=(".py", ".pyi", ".pyw"),
        filenames=("pyproject.toml", "requirements.txt", "setup.py"),
        tools=(
            "python",
            "ruff",
            "mypy",
            "pyright",
            "pyright-langserver",
            "pytest",
            "pip",
            "uv",
            "pdb",
        ),
        essential_roles=frozenset({R.INTERPRETER}),
        expected_roles=frozenset(
            {
                R.INTERPRETER,
                R.LINTER,
                R.FORMATTER,
                R.TYPE_CHECKER,
                R.TEST_RUNNER,
                R.PACKAGE_MANAGER,
                R.DEBUGGER,
            }
        ),
        tree_sitter="python",
        description="IA, ciencia de datos, backend, automatización",
    ),
)
