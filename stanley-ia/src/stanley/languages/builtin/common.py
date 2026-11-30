"""Herramientas transversales (control de versiones)."""

from stanley.languages.spec import LanguageSpec
from stanley.tools.spec import ToolRole as R
from stanley.tools.spec import ToolSpec, tool

TOOLS: tuple[ToolSpec, ...] = (
    tool("git", "Git", {R.VCS}, "git"),
    tool("gh", "GitHub CLI", {R.VCS}, "gh"),
)

LANGUAGES: tuple[LanguageSpec, ...] = ()
