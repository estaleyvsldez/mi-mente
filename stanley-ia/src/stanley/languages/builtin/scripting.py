"""Swift, PHP, R, Bash y PowerShell — niveles B y C."""

from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole as R
from stanley.tools.spec import ToolSpec, tool

TOOLS: tuple[ToolSpec, ...] = (
    tool("swift", "Swift", {R.COMPILER, R.BUILD, R.TEST_RUNNER, R.PACKAGE_MANAGER}, "swift"),
    tool("php", "PHP (php -l como linter)", {R.INTERPRETER, R.LINTER}, "php"),
    tool("composer", "Composer", {R.PACKAGE_MANAGER}, "composer"),
    tool("rscript", "R (Rscript)", {R.INTERPRETER}, "Rscript"),
    tool("bash", "Bash", {R.INTERPRETER}, "bash"),
    tool("shellcheck", "ShellCheck", {R.LINTER}, "shellcheck"),
    tool("shfmt", "shfmt", {R.FORMATTER}, "shfmt"),
    tool("pwsh", "PowerShell 7", {R.INTERPRETER}, "pwsh"),
    tool(
        "windows-powershell",
        "Windows PowerShell 5.1",
        {R.INTERPRETER},
        "powershell",
        version_args=("-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"),
    ),
)

LANGUAGES: tuple[LanguageSpec, ...] = (
    LanguageSpec(
        id="swift",
        name="Swift",
        tier=Tier.C,
        extensions=(".swift",),
        filenames=("Package.swift",),
        tools=("swift",),
        essential_roles=frozenset({R.COMPILER}),
        expected_roles=frozenset({R.COMPILER, R.BUILD, R.TEST_RUNNER}),
        tree_sitter="swift",
        description="Aplicaciones iOS y macOS",
    ),
    LanguageSpec(
        id="php",
        name="PHP",
        tier=Tier.C,
        extensions=(".php",),
        filenames=("composer.json",),
        tools=("php", "composer"),
        essential_roles=frozenset({R.INTERPRETER}),
        expected_roles=frozenset({R.INTERPRETER, R.LINTER, R.PACKAGE_MANAGER}),
        tree_sitter="php",
        description="Desarrollo web y backend",
    ),
    LanguageSpec(
        id="r",
        name="R",
        tier=Tier.C,
        extensions=(".r",),
        filenames=("DESCRIPTION",),
        tools=("rscript",),
        essential_roles=frozenset({R.INTERPRETER}),
        expected_roles=frozenset({R.INTERPRETER}),
        tree_sitter="r",
        description="Estadística, análisis de datos, investigación",
    ),
    LanguageSpec(
        id="bash",
        name="Bash",
        tier=Tier.B,
        extensions=(".sh", ".bash"),
        tools=("bash", "shellcheck", "shfmt"),
        essential_roles=frozenset({R.INTERPRETER}),
        expected_roles=frozenset({R.INTERPRETER, R.LINTER, R.FORMATTER}),
        tree_sitter="bash",
        description="Automatización y administración en Linux/WSL",
    ),
    LanguageSpec(
        id="powershell",
        name="PowerShell",
        tier=Tier.C,
        extensions=(".ps1", ".psm1", ".psd1"),
        tools=("pwsh", "windows-powershell"),
        essential_roles=frozenset({R.INTERPRETER}),
        expected_roles=frozenset({R.INTERPRETER}),
        tree_sitter="powershell",
        description="Automatización y administración en Windows",
    ),
)
