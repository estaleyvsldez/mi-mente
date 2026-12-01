"""Ejecución controlada de comandos del sistema y niveles de aislamiento.

**Implementado:** :class:`SafeCommandRunner`, solo para comandos de LECTURA conocidos (lista
blanca), sin shell, con tiempo límite, salida acotada, entorno mínimo y directorio temporal que se
elimina al terminar. Cada ejecución queda registrada como acción.

**No implementado todavía (se declara, no se simula):** el aislamiento fuerte para herramientas de
alto riesgo (escáneres activos de terceros, análisis dinámico de malware). Depende del sandbox del
Bloque 3 (E2: bubblewrap/espacios de nombres en Linux/WSL2) o de una máquina virtual dedicada.
Mientras no exista, :meth:`IsolationProvider.require` rechaza esas herramientas.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


class IsolationLevel(StrEnum):
    TRUSTED_READONLY = "trusted_readonly"  # comandos de lectura del sistema, en lista blanca
    NAMESPACED = "namespaced"  # sin red, sistema de archivos restringido (pendiente: Bloque 3 E2)
    VIRTUAL_MACHINE = "virtual_machine"  # VM desechable (pendiente: análisis dinámico de malware)


class IsolationUnavailable(Exception):
    """El nivel de aislamiento exigido no existe en este equipo: la herramienta no se ejecuta."""


#: Comandos permitidos y sus argumentos fijos permitidos (solo lectura).
ALLOWED_COMMANDS: dict[str, tuple[tuple[str, ...], ...]] = {
    "netstat": (("-ano",), ("-an",)),
}
MAX_OUTPUT_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class CommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    truncated: bool


class IsolationProvider:
    available: frozenset[IsolationLevel] = frozenset({IsolationLevel.TRUSTED_READONLY})

    def require(self, level: IsolationLevel) -> None:
        if level not in self.available:
            raise IsolationUnavailable(
                f"Aislamiento '{level.value}' no disponible en este equipo: la herramienta no se "
                "ejecuta (pendiente: sandbox del Bloque 3 E2 o VM dedicada)"
            )


class SafeCommandRunner:
    def __init__(self, timeout: float, record: Callable[[str, str], None]) -> None:
        self.timeout = timeout
        self.record = record

    def run(self, name: str, args: tuple[str, ...]) -> CommandResult:
        allowed = ALLOWED_COMMANDS.get(name)
        if allowed is None or args not in allowed:
            raise PermissionError(f"Comando no permitido: {name} {' '.join(args)}")
        executable = shutil.which(name)
        if executable is None:
            raise FileNotFoundError(f"{name} no está instalado")
        env = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "LANG"}}
        command = [executable, *args]
        self.record("run_command", " ".join(command))
        with tempfile.TemporaryDirectory(prefix="stanley-cyber-") as workdir:
            completed = subprocess.run(  # noqa: S603 - lista blanca, sin shell
                command,
                capture_output=True,
                timeout=self.timeout,
                cwd=workdir,
                env=env,
                stdin=subprocess.DEVNULL,
                check=False,
            )
        stdout = completed.stdout[:MAX_OUTPUT_BYTES]
        return CommandResult(
            command=command,
            returncode=completed.returncode,
            stdout=stdout.decode("utf-8", errors="replace"),
            stderr=completed.stderr[:65536].decode("utf-8", errors="replace"),
            truncated=len(completed.stdout) > MAX_OUTPUT_BYTES,
        )
