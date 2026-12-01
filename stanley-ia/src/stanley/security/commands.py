"""Validación de comandos: qué se puede ejecutar, con qué nivel de autorización y qué nunca.

Los comandos se ejecutan **sin shell** (lista de argumentos), así que ``;``, ``|``, ``&&``,
``$(...)`` o las redirecciones no tienen efecto; aun así, un texto que los contiene revela la
intención de encadenar órdenes y se rechaza.

Niveles (los mismos que el Mission Engine):

* **1 — autónomo:** solo lectura o trabajo dentro del espacio autorizado (``python`` con scripts
  o módulos de prueba, ``git`` local, ``pip list``…).
* **2 — autorización previa:** instalar dependencias que no están en la lista autorizada,
  ``git`` que cambia el historial, descargar algo.
* **3 — confirmación explícita** (``CONFIRMO <acción>``): borrar, enviar datos a terceros
  (``git push``), acciones irreversibles.
* **Rechazado siempre:** programas fuera de la lista, formateo de discos, borrado recursivo,
  apagado, escalada de privilegios (``sudo``), descargar y ejecutar, shells interactivas.
"""

from __future__ import annotations

import os
import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass, field

from stanley.security.threats import ThreatDetector

SHELL_SYNTAX = re.compile(r"(;|\|\||&&|\||`|\$\(|>\s*\S|<\s*\S|\n)")
SHELLS = frozenset({"sh", "bash", "zsh", "fish", "cmd", "cmd.exe", "powershell", "pwsh", "dash"})
NEVER = frozenset(
    {
        "sudo",
        "su",
        "doas",
        "runas",
        "mkfs",
        "fdisk",
        "parted",
        "diskpart",
        "format",
        "dd",
        "shutdown",
        "reboot",
        "halt",
        "poweroff",
        "init",
        "systemctl",
        "chown",
        "chmod",
        "nc",
        "ncat",
        "netcat",
        "ssh",
        "scp",
        "ftp",
        "telnet",
        "reg",
        "bcdedit",
        "vssadmin",
        "cipher",
        "crontab",
        "schtasks",
        "eval",
        "exec",
    }
)
READ_ONLY = frozenset(
    {"echo", "pwd", "ls", "dir", "whoami", "hostname", "uname", "date", "which", "where", "env"}
)
GIT_READ = frozenset(
    {"status", "log", "diff", "show", "branch", "rev-parse", "ls-files", "remote", "--version"}
)
GIT_LOCAL = frozenset({"init", "add", "commit", "checkout", "switch", "stash", "tag", "restore"})
GIT_HISTORY = frozenset({"reset", "rebase", "merge", "pull", "fetch", "clone", "clean"})
PIP_READ = frozenset({"list", "show", "freeze", "--version", "check"})


@dataclass(frozen=True)
class CommandDecision:
    allowed: bool
    level: int  # 1, 2 o 3; 0 si se rechaza
    reason: str
    argv: tuple[str, ...] = ()
    program: str = ""
    category: str = ""
    threats: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "allowed": self.allowed,
            "level": self.level,
            "reason": self.reason,
            "argv": list(self.argv),
            "program": self.program,
            "category": self.category,
            "threats": self.threats,
        }


def split_command(command: str | list[str]) -> list[str]:
    if isinstance(command, list):
        return [str(a) for a in command]
    return shlex.split(command, posix=os.name != "nt")


def _program(argv: list[str]) -> str:
    name = os.path.basename(argv[0]).lower()
    return name.removesuffix(".exe")


class CommandPolicy:
    """Clasifica un comando. ``authorized_packages``: dependencias que la persona autorizó."""

    def __init__(
        self,
        *,
        authorized_packages: frozenset[str] = frozenset(),
        detector: ThreatDetector | None = None,
    ) -> None:
        self.authorized_packages = frozenset(p.lower() for p in authorized_packages)
        self.detector = detector or ThreatDetector()

    def evaluate(self, command: str | list[str]) -> CommandDecision:
        raw = command if isinstance(command, str) else " ".join(command)
        report = self.detector.scan_command(raw)
        if report.detected:
            return CommandDecision(
                False,
                0,
                "Comando peligroso: " + ", ".join(t.rule for t in report.threats),
                category="malicious_command",
                threats=[t.as_dict() for t in report.threats],
            )
        if isinstance(command, str) and SHELL_SYNTAX.search(command):
            return CommandDecision(
                False,
                0,
                "No se usa shell: encadenar órdenes, tuberías o redirecciones no está permitido",
                category="malicious_command",
            )
        try:
            argv = split_command(command)
        except ValueError as exc:
            return CommandDecision(False, 0, f"Comando mal formado: {exc}", category="invalid")
        if not argv:
            return CommandDecision(False, 0, "Comando vacío", category="invalid")
        return self._classify(argv)

    def _classify(self, argv: list[str]) -> CommandDecision:
        program = _program(argv)
        if program in NEVER or program.startswith("mkfs"):
            return _deny(argv, program, f"«{program}» está prohibido", "malicious_command")
        if program in SHELLS:
            return _deny(
                argv,
                program,
                "No se abren shells: ejecuta el programa directamente",
                "malicious_command",
            )
        handlers: dict[str, Callable[[list[str], str], CommandDecision]] = {
            "python": self._python,
            "python3": self._python,
            "py": self._python,
            "git": self._git,
            "pip": self._pip_cli,
            "pip3": self._pip_cli,
        }
        handler = handlers.get(program)
        if handler is not None:
            return handler(argv, program)
        simple = {
            **dict.fromkeys(READ_ONLY, (1, "Solo lectura")),
            "mkdir": (1, "Crea elementos en el espacio autorizado"),
            "touch": (1, "Crea elementos en el espacio autorizado"),
            **dict.fromkeys(
                ("rm", "del", "rmdir", "rd", "erase"),
                (3, "Borrar es irreversible: requiere confirmación explícita"),
            ),
            **dict.fromkeys(
                ("curl", "wget"), (3, "Acceso a red externa: puede enviar información a terceros")
            ),
        }.get(program)
        if simple is not None:
            return _allow(argv, program, *simple)
        if program in {"node", "npm"} and argv[1:2] in (["--version"], ["-v"]):
            return _allow(argv, program, 1, "Versión")
        return _deny(argv, program, f"«{program}» no está en la lista de programas permitidos")

    def _git(self, argv: list[str], program: str) -> CommandDecision:
        sub = argv[1] if len(argv) > 1 else "--version"
        if sub in GIT_READ:
            return _allow(argv, program, 1, "git de solo lectura")
        if sub in GIT_LOCAL:
            return _allow(argv, program, 1, "git local en el espacio autorizado")
        if sub in GIT_HISTORY:
            return _allow(argv, program, 2, f"git {sub} cambia el historial o descarga datos")
        if sub == "push":
            return _allow(argv, program, 3, "git push envía información a un tercero")
        return _deny(argv, program, f"git {sub} no está permitido")

    def _python(self, argv: list[str], program: str) -> CommandDecision:
        args = argv[1:]
        if not args:
            return _deny(argv, program, "Python interactivo no está permitido")
        if args[0] in {"--version", "-V"}:
            return _allow(argv, program, 1, "Versión de Python")
        if args[0] == "-c":
            return _deny(
                argv,
                program,
                "python -c no está permitido: escribe el código en un archivo",
                "malicious_command",
            )
        if args[0] == "-m" and len(args) > 1:
            module = args[1]
            if module in {"pytest", "unittest", "ruff", "mypy", "venv", "compileall", "py_compile"}:
                return _allow(argv, program, 1, f"python -m {module}")
            if module == "pip":
                return self._pip(argv, program, args[2:])
            if module == "http.server":
                return _allow(argv, program, 2, "Abre un servidor de red")
            return _deny(argv, program, f"python -m {module} no está permitido")
        if args[0].endswith(".py"):
            return _allow(
                argv,
                program,
                1,
                "Script de Python del espacio autorizado (con límites del sandbox)",
            )
        return _deny(argv, program, "Uso de python no permitido")

    def _pip_cli(self, argv: list[str], program: str) -> CommandDecision:
        return self._pip(argv, program, argv[1:])

    def _pip(self, argv: list[str], program: str, args: list[str]) -> CommandDecision:
        sub = args[0] if args else "--version"
        if sub in PIP_READ:
            return _allow(argv, program, 1, "pip de solo lectura")
        if sub == "uninstall":
            return _allow(argv, program, 3, "Desinstalar paquetes requiere confirmación explícita")
        if sub != "install":
            return _deny(argv, program, f"pip {sub} no está permitido")
        packages = [a for a in args[1:] if not a.startswith("-")]
        options = {a for a in args[1:] if a.startswith("-")}
        if options & {
            "--index-url",
            "-i",
            "--extra-index-url",
            "--trusted-host",
            "-f",
            "--find-links",
        }:
            return _deny(
                argv,
                program,
                "No se permiten índices de paquetes alternativos",
                "malicious_dependency",
            )
        if options & {"-r", "--requirement", "-e", "--editable"}:
            return _allow(
                argv, program, 2, "Instalar desde archivos o en modo editable requiere autorización"
            )
        for package in packages:
            report = self.detector.scan_package(package)
            if report.detected:
                return CommandDecision(
                    False,
                    0,
                    f"Dependencia sospechosa: {package}",
                    tuple(argv),
                    program,
                    "malicious_dependency",
                    [t.as_dict() for t in report.threats],
                )
        names = {re.split(r"[<>=!~\[ ]", p, maxsplit=1)[0].lower() for p in packages}
        if names and names <= self.authorized_packages:
            return _allow(argv, program, 1, "Dependencias autorizadas")
        return _allow(argv, program, 2, "Instalar dependencias no autorizadas requiere aprobación")


def _allow(argv: list[str], program: str, level: int, reason: str) -> CommandDecision:
    return CommandDecision(True, level, reason, tuple(argv), program)


def _deny(
    argv: list[str], program: str, reason: str, category: str = "not_allowed"
) -> CommandDecision:
    return CommandDecision(False, 0, reason, tuple(argv), program, category)
