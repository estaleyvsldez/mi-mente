"""Terminal Manager: comandos controlados, sin shell, dentro del sandbox.

1. :class:`~stanley.security.CommandPolicy` decide si el comando está permitido y su nivel.
2. Cada argumento que parece una ruta se valida con el File Manager (no puede salir de las raíces
   autorizadas) y el directorio de trabajo también.
3. ``python`` se sustituye por el intérprete con el que corre STANLEY (funciona igual en Windows).
4. Se ejecuta en el :class:`~stanley.security.SandboxManager` con tiempo límite, límites de
   recursos, sin variables ``STANLEY_*`` y, si el sistema lo permite, **sin red** (salvo
   ``network=True``, que se registra).
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from pathlib import Path

from stanley.computer.errors import ActionError
from stanley.computer.files import FileManager
from stanley.security import CommandDecision, CommandPolicy, Limits, SandboxManager, SandboxResult
from stanley.security.sandbox import SandboxedProcess

PYTHON_NAMES = {"python", "python3", "py", "python.exe"}
# Opciones cuyo valor siguiente es texto, no una ruta (mensajes, formatos, configuración de git).
VALUE_FLAGS = frozenset({"-m", "--message", "-c", "--format", "--pretty", "--author", "-k"})


def _looks_like_path(arg: str) -> bool:
    if arg.startswith("-") or "://" in arg or "=" in arg:
        return False
    return "/" in arg or "\\" in arg or arg.startswith(".") or arg == ".."


class TerminalManager:
    def __init__(self, policy: CommandPolicy, sandbox: SandboxManager, files: FileManager) -> None:
        self.policy = policy
        self.sandbox = sandbox
        self.files = files

    def check(self, command: str | list[str], cwd: Path) -> tuple[CommandDecision, list[str]]:
        """Decisión de la política y ``argv`` final (con rutas validadas)."""
        decision = self.policy.evaluate(command)
        if not decision.allowed:
            return decision, []
        argv = list(decision.argv)
        for index, arg in enumerate(argv):
            if index == 0 and arg.lower() in PYTHON_NAMES:
                argv[0] = sys.executable
            elif index > 0 and argv[index - 1] in VALUE_FLAGS:
                continue  # el valor de -m (mensaje), -c (configuración)… no es una ruta
            elif _looks_like_path(arg):
                self.files.resolve(arg, base=cwd)  # lanza ActionError(denied) si escapa
        return decision, argv

    def run(
        self,
        argv: list[str],
        cwd: Path,
        *,
        limits: Limits,
        cancel: threading.Event | None = None,
        on_start: Callable[[SandboxedProcess], None] | None = None,
    ) -> SandboxResult:
        if not cwd.is_dir():
            raise ActionError(f"El directorio de trabajo no existe: {self.files.rel(cwd)}")
        try:
            return self.sandbox.run(argv, cwd, limits=limits, cancel=cancel, on_start=on_start)
        except FileNotFoundError as exc:
            raise ActionError(f"Programa no encontrado: {argv[0]}", kind="fatal") from exc
