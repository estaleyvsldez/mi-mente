"""Go y Rust — nivel B."""

from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole as R
from stanley.tools.spec import ToolSpec, tool

TOOLS: tuple[ToolSpec, ...] = (
    tool(
        "go",
        "Go toolchain",
        {R.COMPILER, R.BUILD, R.TEST_RUNNER, R.PACKAGE_MANAGER},
        "go",
        version_args=("version",),
        version_pattern=r"go(\d+\.\d+(?:\.\d+)?)",
    ),
    tool("gofmt", "gofmt", {R.FORMATTER}, "gofmt", version_args=()),
    tool("gopls", "gopls", {R.LANGUAGE_SERVER}, "gopls", version_args=("version",)),
    tool("dlv", "Delve", {R.DEBUGGER}, "dlv", version_args=("version",)),
    tool("rustc", "rustc", {R.COMPILER}, "rustc"),
    tool("cargo", "Cargo", {R.BUILD, R.TEST_RUNNER, R.PACKAGE_MANAGER}, "cargo"),
    tool("rustfmt", "rustfmt", {R.FORMATTER}, "rustfmt"),
    tool("clippy", "Clippy", {R.LINTER}, "cargo-clippy"),
    tool("rust-analyzer", "rust-analyzer", {R.LANGUAGE_SERVER}, "rust-analyzer"),
)

LANGUAGES: tuple[LanguageSpec, ...] = (
    LanguageSpec(
        id="go",
        name="Go",
        tier=Tier.B,
        extensions=(".go",),
        filenames=("go.mod",),
        tools=("go", "gofmt", "gopls", "dlv"),
        essential_roles=frozenset({R.COMPILER}),
        expected_roles=frozenset({R.COMPILER, R.TEST_RUNNER, R.FORMATTER, R.PACKAGE_MANAGER}),
        tree_sitter="go",
        description="Sistemas distribuidos, microservicios, infraestructura",
    ),
    LanguageSpec(
        id="rust",
        name="Rust",
        tier=Tier.B,
        extensions=(".rs",),
        filenames=("Cargo.toml",),
        tools=("rustc", "cargo", "rustfmt", "clippy", "rust-analyzer"),
        essential_roles=frozenset({R.COMPILER}),
        expected_roles=frozenset(
            {R.COMPILER, R.BUILD, R.TEST_RUNNER, R.FORMATTER, R.LINTER, R.PACKAGE_MANAGER}
        ),
        tree_sitter="rust",
        description="Seguridad de memoria, alto rendimiento, herramientas",
    ),
)
