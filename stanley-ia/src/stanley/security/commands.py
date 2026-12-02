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
    {
        "status",
        "log",
        "diff",
        "show",
        "rev-parse",
        "ls-files",
        "remote",
        "--version",
        "rev-list",
        "blame",
        "shortlog",
        "describe",
        "cat-file",
        "grep",
    }
)
GIT_NETWORK = frozenset({"pull", "fetch", "clone"})
# Claves de «git -c» permitidas: identidad y opciones inocuas. Las que ejecutan órdenes
# (core.sshCommand, core.pager, core.editor, alias.*, credential.helper…) se rechazan.
GIT_CONFIG_KEYS = frozenset(
    {
        "user.name",
        "user.email",
        "core.hookspath",
        "init.defaultbranch",
        "commit.gpgsign",
        "core.autocrlf",
        "color.ui",
        "advice.detachedhead",
        "core.quotepath",
    }
)
# Compiladores y comprobadores (Bloque 13, STANLEY DEV): trabajan sobre archivos del proyecto
COMPILERS = frozenset(
    {"tsc", "javac", "java", "g++", "gcc", "clang", "clang++", "c++", "cc", "cl", "dotnet"}
)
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
            "node": self._node,
            "npm": self._npm,
            "ffmpeg": self._ffmpeg,
            "ffprobe": self._ffmpeg,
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
        if program in COMPILERS:
            return _allow(
                argv, program, 1, "Compilar o comprobar código del proyecto (en el sandbox)"
            )
        return _deny(argv, program, f"«{program}» no está en la lista de programas permitidos")

    def _git(self, argv: list[str], program: str) -> CommandDecision:
        rest = argv[1:]
        while rest and rest[0] in {"-c", "--no-pager"}:  # opciones globales permitidas
            if rest[0] == "--no-pager":
                rest = rest[1:]
                continue
            if len(rest) < 2 or rest[1].split("=", 1)[0].lower() not in GIT_CONFIG_KEYS:
                key = rest[1].split("=", 1)[0] if len(rest) > 1 else ""
                return _deny(
                    argv,
                    program,
                    f"git -c {key} no está permitido (puede ejecutar órdenes)",
                    "malicious_command",
                )
            rest = rest[2:]
        if rest and rest[0].startswith("-") and rest[0] != "--version":
            return _deny(argv, program, f"Opción global de git no permitida: {rest[0]}")
        sub, args = (rest[0], rest[1:]) if rest else ("--version", [])
        return self._git_subcommand(argv, program, sub, args)

    def _git_subcommand(
        self, argv: list[str], program: str, sub: str, args: list[str]
    ) -> CommandDecision:
        flags = set(args)
        if sub in GIT_READ or (sub == "stash" and args[:1] in ([], ["list"], ["show"])):
            return _allow(argv, program, 1, "git de solo lectura")
        if sub in {"init", "add", "commit", "tag"} or (sub == "stash" and args[:1] == ["push"]):
            return _allow(argv, program, 1, "git local (no se pierde trabajo)")
        if sub == "branch":
            if flags & {"-d", "-D", "--delete", "-m", "-M", "-f", "--force"}:
                return _allow(argv, program, 2, "Borrar o renombrar ramas requiere autorización")
            return _allow(argv, program, 1, "Listar o crear ramas")
        if sub in {"switch", "checkout"}:
            return self._git_switch(argv, program, sub, args)
        if sub in {"restore", "reset", "rebase", "merge", "revert", "cherry-pick", "stash"}:
            return _allow(argv, program, 2, f"git {sub} cambia el historial o descarta cambios")
        if sub == "clean":
            return _allow(
                argv, program, 3, "git clean borra archivos sin seguimiento (irreversible)"
            )
        if sub in GIT_NETWORK:
            return _allow(argv, program, 2, f"git {sub} descarga datos de la red")
        if sub == "push":
            return _allow(argv, program, 3, "git push envía información a un tercero")
        return _deny(argv, program, f"git {sub} no está permitido")

    @staticmethod
    def _git_switch(argv: list[str], program: str, sub: str, args: list[str]) -> CommandDecision:
        flags = set(args)
        discards = flags & {"-f", "--force", "--", ".", "--discard-changes", "-p"}
        if discards or (sub == "checkout" and len(args) > 1 and not flags & {"-b", "-B"}):
            return _allow(
                argv, program, 2, "Puede descartar cambios sin confirmar: requiere autorización"
            )
        return _allow(argv, program, 1, "Cambiar o crear rama (git rechaza si hay conflicto)")

    def _node(self, argv: list[str], program: str) -> CommandDecision:
        args = argv[1:]
        if not args or args[0] in {"-e", "--eval", "-p", "--print", "-i", "--interactive"}:
            return _deny(argv, program, "node interactivo o con código en línea no está permitido")
        if args[0] in {"--version", "-v", "--check", "-c", "--test"} or args[0].endswith(
            (".js", ".mjs", ".cjs")
        ):
            return _allow(
                argv, program, 1, "node: comprobar, probar o ejecutar un archivo del proyecto"
            )
        return _deny(argv, program, f"node {args[0]} no está permitido")

    def _ffmpeg(self, argv: list[str], program: str) -> CommandDecision:
        """ffmpeg/ffprobe confinados a la carpeta de trabajo (Bloque 15, STANLEY MEDIA).

        ffmpeg puede leer y escribir por red y abrir archivos desde filtros. Solo se permiten
        rutas relativas sin ``..``, sin protocolos ni filtros u opciones que lean archivos o
        carguen código.
        """
        reason = ffmpeg_violation(argv[1:])
        if reason:
            return _deny(argv, program, f"{program}: {reason}", "malicious_command")
        return _allow(argv, program, 1, f"{program} sobre archivos de la carpeta de trabajo")

    def _npm(self, argv: list[str], program: str) -> CommandDecision:
        sub = argv[1] if len(argv) > 1 else ""
        if sub in {"--version", "-v", "ls", "list", "outdated", "audit"}:
            return _allow(argv, program, 1, "npm de solo lectura")
        if sub in {"test", "t", "run", "run-script"}:
            return _allow(argv, program, 1, "Scripts del propio proyecto (en el sandbox)")
        if sub in {"install", "i", "ci", "add", "update"}:
            return _allow(argv, program, 2, "Instalar dependencias requiere autorización (red)")
        if sub in {"uninstall", "remove", "rm"}:
            return _allow(argv, program, 3, "Desinstalar paquetes requiere confirmación explícita")
        return _deny(argv, program, f"npm {sub} no está permitido")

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


# --- ffmpeg / ffprobe (Bloque 15) -----------------------------------------------------------------
# Protocolos de red de ffmpeg (``esquema://``) y pseudoprotocolos locales (``esquema:``)
_FF_PROTOCOL = re.compile(
    r"(?<![a-z0-9_+.-])([a-z][a-z0-9+.-]{1,20})://"
    r"|(?<![a-z0-9_.-])(pipe|fd|file|data|subfile|concat|concatf|crypto|async|cache|bluray|"
    r"hls|gopher|unix|tee)\s*:",
    re.IGNORECASE,
)
_FF_ABSOLUTE = re.compile(r"(^|[=':,;\[\s])\s*'?(/|\\|[A-Za-z]:[\\/])")
_FF_PARENT = re.compile(r"(^|[\\/=':,;\s])\.\.([\\/'\s:,;]|$)")
_FF_FILTERS = re.compile(
    r"(?<![a-z0-9_])(movie|amovie|sendcmd|asendcmd|zmq|azmq|ladspa|lv2|frei0r|frei0r_src)"
    r"(?![a-z0-9_])",
    re.IGNORECASE,
)
_FF_OPTIONS = frozenset(
    {
        "-protocol_whitelist",
        "-protocol_blacklist",
        "-safe",
        "-filter_script",
        "-filter_complex_script",
        "-dump_attachment",
        "-attach",
        "-hwaccel_device",
        "-init_hw_device",
        "-dumpgraph",
        "-progress",
        "-vstats_file",
        "-sdp_file",
        "-report",
    }
)


def ffmpeg_violation(args: list[str]) -> str:
    """Motivo por el que unos argumentos de ffmpeg/ffprobe no se permiten ("" si se permiten)."""
    lavfi_input = False
    for i, arg in enumerate(args):
        option = arg.split(":", 1)[0].lower()
        previous = args[i - 1].split(":", 1)[0].lower() if i else ""
        if arg.startswith("-/") or option in _FF_OPTIONS:
            return f"la opción {arg} no está permitida (lee o escribe archivos sin control)"
        if previous == "-f" and arg.lower() == "concat":
            return "el demuxer concat lee listas de archivos: usa el filtro concat"
        if _FF_PROTOCOL.search(arg):
            return "no se permiten URL ni protocolos (solo archivos locales)"
        if _FF_ABSOLUTE.search(arg):
            return "solo rutas relativas a la carpeta de trabajo"
        if _FF_PARENT.search(arg):
            return "no se permite salir de la carpeta de trabajo (..)"
        is_graph = previous in _FILTER_OPTIONS or (previous == "-i" and lavfi_input)
        if is_graph and _FF_FILTERS.search(arg):
            return "ese filtro lee archivos o carga código externo"
        if previous == "-i":
            lavfi_input = False
        if previous == "-f":
            lavfi_input = arg.lower() == "lavfi"
    return ""


_FILTER_OPTIONS = frozenset({"-vf", "-af", "-filter", "-filter_complex", "-lavfi"})


def _allow(argv: list[str], program: str, level: int, reason: str) -> CommandDecision:
    return CommandDecision(True, level, reason, tuple(argv), program)


def _deny(
    argv: list[str], program: str, reason: str, category: str = "not_allowed"
) -> CommandDecision:
    return CommandDecision(False, 0, reason, tuple(argv), program, category)
