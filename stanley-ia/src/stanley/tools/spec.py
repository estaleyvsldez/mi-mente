"""Descripción declarativa de una herramienta de programación (``ToolSpec``)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

_ID = re.compile(r"^[a-z][a-z0-9_.+-]{0,40}$")
DEFAULT_VERSION_PATTERN = r"(\d+\.\d+(?:\.\d+)?)"


class ToolRole(StrEnum):
    INTERPRETER = "interpreter"
    COMPILER = "compiler"
    BUILD = "build"
    LINTER = "linter"
    FORMATTER = "formatter"
    TYPE_CHECKER = "type_checker"
    TEST_RUNNER = "test_runner"
    PACKAGE_MANAGER = "package_manager"
    LANGUAGE_SERVER = "language_server"
    DEBUGGER = "debugger"
    VCS = "vcs"
    ANALYZER = "analyzer"


@dataclass(frozen=True)
class ToolSpec:
    """Herramienta detectable.

    Se detecta de una de dos formas:

    * ``executables``: nombres de ejecutable candidatos, en orden de preferencia. Se busca cada uno
      en el ``PATH`` y se comprueba que responde a ``version_args``.
    * ``python_module``: módulo importable en el intérprete que ejecuta STANLEY.
    """

    id: str
    name: str
    roles: frozenset[ToolRole]
    executables: tuple[str, ...] = ()
    version_args: tuple[str, ...] = ("--version",)
    version_pattern: str = DEFAULT_VERSION_PATTERN
    python_module: str | None = None
    version_attr: str | None = None

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.id):
            raise ValueError(f"Identificador de herramienta inválido: {self.id!r}")
        if not self.roles:
            raise ValueError(f"La herramienta {self.id!r} debe declarar al menos un rol")
        if bool(self.executables) == bool(self.python_module):
            raise ValueError(
                f"La herramienta {self.id!r} debe declarar ejecutables o un módulo de Python "
                "(exactamente uno de los dos)"
            )
        re.compile(self.version_pattern)


def tool(
    tool_id: str,
    name: str,
    roles: set[ToolRole] | frozenset[ToolRole],
    *executables: str,
    version_args: tuple[str, ...] = ("--version",),
    version_pattern: str = DEFAULT_VERSION_PATTERN,
) -> ToolSpec:
    """Atajo para declarar herramientas ejecutables."""
    return ToolSpec(
        tool_id,
        name,
        frozenset(roles),
        executables=executables,
        version_args=version_args,
        version_pattern=version_pattern,
    )


def py_module(
    tool_id: str,
    name: str,
    roles: set[ToolRole] | frozenset[ToolRole],
    module: str,
    *,
    version_attr: str | None = None,
) -> ToolSpec:
    """Atajo para declarar herramientas que son módulos de Python."""
    return ToolSpec(
        tool_id, name, frozenset(roles), python_module=module, version_attr=version_attr
    )
