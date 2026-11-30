"""Java, Kotlin y C# — niveles B y C."""

from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole as R
from stanley.tools.spec import ToolSpec, tool

TOOLS: tuple[ToolSpec, ...] = (
    tool(
        "java",
        "Java runtime",
        {R.INTERPRETER},
        "java",
        version_args=("-version",),
        version_pattern=r'version "?(\d+(?:\.\d+)*)',
    ),
    tool(
        "javac",
        "javac",
        {R.COMPILER},
        "javac",
        version_args=("-version",),
        version_pattern=r"javac (\d+(?:\.\d+)*)",
    ),
    tool("jdb", "jdb", {R.DEBUGGER}, "jdb", version_args=("-version",)),
    tool("maven", "Maven", {R.BUILD, R.PACKAGE_MANAGER, R.TEST_RUNNER}, "mvn"),
    tool("gradle", "Gradle", {R.BUILD, R.PACKAGE_MANAGER, R.TEST_RUNNER}, "gradle"),
    tool("kotlinc", "Kotlin compiler", {R.COMPILER}, "kotlinc", version_args=("-version",)),
    tool("ktlint", "ktlint", {R.LINTER, R.FORMATTER}, "ktlint"),
    tool(
        "dotnet",
        ".NET SDK",
        {R.COMPILER, R.BUILD, R.TEST_RUNNER, R.PACKAGE_MANAGER, R.FORMATTER},
        "dotnet",
    ),
)

LANGUAGES: tuple[LanguageSpec, ...] = (
    LanguageSpec(
        id="java",
        name="Java",
        tier=Tier.B,
        extensions=(".java",),
        filenames=("pom.xml", "build.gradle", "build.gradle.kts"),
        tools=("javac", "java", "jdb", "maven", "gradle"),
        essential_roles=frozenset({R.COMPILER, R.INTERPRETER}),
        expected_roles=frozenset({R.COMPILER, R.INTERPRETER, R.BUILD, R.TEST_RUNNER, R.DEBUGGER}),
        tree_sitter="java",
        description="Aplicaciones empresariales, backend, Android",
    ),
    LanguageSpec(
        id="kotlin",
        name="Kotlin",
        tier=Tier.C,
        extensions=(".kt", ".kts"),
        tools=("kotlinc", "java", "gradle", "ktlint"),
        essential_roles=frozenset({R.COMPILER, R.INTERPRETER}),
        expected_roles=frozenset({R.COMPILER, R.INTERPRETER, R.BUILD, R.LINTER}),
        tree_sitter="kotlin",
        description="Aplicaciones Android",
    ),
    LanguageSpec(
        id="csharp",
        name="C#",
        tier=Tier.B,
        extensions=(".cs", ".csx"),
        tools=("dotnet",),
        essential_roles=frozenset({R.COMPILER}),
        expected_roles=frozenset({R.COMPILER, R.BUILD, R.TEST_RUNNER, R.PACKAGE_MANAGER}),
        tree_sitter="csharp",
        description="Aplicaciones empresariales, backend, videojuegos",
    ),
)
