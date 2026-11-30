"""JavaScript y TypeScript — nivel A."""

from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole as R
from stanley.tools.spec import ToolSpec, tool

TOOLS: tuple[ToolSpec, ...] = (
    tool(
        "node",
        "Node.js (incluye node --test e inspector)",
        {R.INTERPRETER, R.TEST_RUNNER, R.DEBUGGER},
        "node",
    ),
    tool("npm", "npm", {R.PACKAGE_MANAGER}, "npm"),
    tool("tsc", "TypeScript compiler", {R.COMPILER, R.TYPE_CHECKER}, "tsc"),
    tool("eslint", "ESLint", {R.LINTER}, "eslint"),
    tool("prettier", "Prettier", {R.FORMATTER}, "prettier"),
    tool(
        "typescript-language-server",
        "TypeScript Language Server",
        {R.LANGUAGE_SERVER},
        "typescript-language-server",
    ),
)

_JS_ROLES = frozenset(
    {R.INTERPRETER, R.LINTER, R.FORMATTER, R.TEST_RUNNER, R.PACKAGE_MANAGER, R.DEBUGGER}
)

LANGUAGES: tuple[LanguageSpec, ...] = (
    LanguageSpec(
        id="javascript",
        name="JavaScript",
        tier=Tier.A,
        extensions=(".js", ".mjs", ".cjs", ".jsx"),
        filenames=("package.json",),
        tools=("node", "npm", "eslint", "prettier", "typescript-language-server"),
        essential_roles=frozenset({R.INTERPRETER}),
        expected_roles=_JS_ROLES,
        tree_sitter="javascript",
        description="Web, frontend, backend, automatización web",
    ),
    LanguageSpec(
        id="typescript",
        name="TypeScript",
        tier=Tier.A,
        extensions=(".ts", ".mts", ".cts", ".tsx"),
        filenames=("tsconfig.json",),
        tools=("tsc", "node", "npm", "eslint", "prettier", "typescript-language-server"),
        essential_roles=frozenset({R.COMPILER, R.INTERPRETER}),
        expected_roles=_JS_ROLES | {R.COMPILER, R.TYPE_CHECKER},
        tree_sitter="typescript",
        description="Aplicaciones web escalables, frontend y backend",
    ),
)
