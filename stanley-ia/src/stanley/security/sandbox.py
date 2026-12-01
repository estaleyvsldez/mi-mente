"""Sandbox Manager: ejecución de procesos con límites y aislamiento **declarado con honestidad**.

Qué se aplica realmente (y se informa en ``isolation`` de cada ejecución):

==================  ==========================================  ================================
Control             Linux / macOS                               Windows
==================  ==========================================  ================================
Tiempo máximo       sí (se mata el árbol de procesos)            sí
Memoria             ``RLIMIT_DATA`` en Linux (uso real; las      Job Object (memoria por proceso)
                    reservas de V8/JVM no cuentan),
                    ``RLIMIT_AS`` en otros POSIX
CPU                 ``RLIMIT_CPU``                               Job Object (tiempo de CPU)
Tamaño de archivo   ``RLIMIT_FSIZE``                             no
Nº de archivos      ``RLIMIT_NOFILE``                            no
Nº de procesos      no                                           Job Object (procesos activos)
Red                 espacio de nombres de red propio             **no** (sin aislamiento de red)
                    (``unshare -rn``) con solo 127.0.0.1, si el
                    sistema lo permite; si no, **no** hay
                    aislamiento de red
Sistema de          **no hay aislamiento real**: solo se comprueban las rutas de los argumentos,
archivos            el directorio de trabajo y se usa un directorio temporal propio
Variables           entorno mínimo: **ninguna** variable ``STANLEY_*`` ni credenciales
Limpieza            directorio temporal eliminado; procesos hijos terminados
==================  ==========================================  ================================

No se afirma ningún aislamiento que no se haya comprobado en el propio equipo: la red aislada solo
se declara si la prueba de ``unshare`` funciona al arrancar.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

MAX_OUTPUT = 200_000
ENV_KEEP = frozenset({"PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "LANG", "LC_ALL", "COMSPEC"})
_probe_lock = threading.Lock()
_network_probe: bool | None = None


@dataclass(frozen=True)
class Limits:
    timeout_s: float = 60.0
    memory_mb: int = 1024
    cpu_s: int = 120
    file_mb: int = 200
    open_files: int = 256
    processes: int = 32
    network: bool = False  # False: sin red si el sistema permite aislarla

    def as_dict(self) -> dict[str, Any]:
        return {
            "timeout_s": self.timeout_s,
            "memory_mb": self.memory_mb,
            "cpu_s": self.cpu_s,
            "file_mb": self.file_mb,
            "open_files": self.open_files,
            "processes": self.processes,
            "network": self.network,
        }


@dataclass
class SandboxResult:
    returncode: int | None
    output: str
    duration_s: float
    timed_out: bool = False
    cancelled: bool = False
    isolation: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out and not self.cancelled


def network_isolation_available() -> bool:
    """Comprueba (una vez) que ``unshare -rn`` funciona de verdad en este equipo."""
    global _network_probe
    with _probe_lock:
        if _network_probe is None:
            _network_probe = False
            unshare = shutil.which("unshare")
            if sys.platform.startswith("linux") and unshare:
                try:
                    probe = subprocess.run(  # noqa: S603 - binario del sistema, argumentos fijos
                        [*_netns_prefix(unshare), sys.executable, "-c", "pass"],
                        capture_output=True,
                        timeout=10,
                        check=False,
                    )
                    _network_probe = probe.returncode == 0
                except (OSError, subprocess.SubprocessError):
                    _network_probe = False
        return _network_probe


def _netns_prefix(unshare: str) -> list[str]:
    """``unshare -rn`` + lanzador que enciende ``lo`` (127.0.0.1 funciona; el exterior, no)."""
    launcher = Path(__file__).with_name("netns_launch.py")
    return [unshare, "-rn", "--", sys.executable, "-I", str(launcher)]


def _posix_limits(limits: Limits) -> Callable[[], None]:
    def apply() -> None:
        if sys.platform == "win32":
            return
        import resource  # solo POSIX

        mb = 1024 * 1024
        # Linux: RLIMIT_DATA cuenta la memoria privada escribible (uso real). RLIMIT_AS cuenta
        # también las *reservas* de espacio de direcciones: V8 (Node.js) y la JVM reservan
        # regiones grandes que no usan y abortan al arrancar con un límite que no les afecta de
        # verdad. En otros POSIX se mantiene RLIMIT_AS.
        memory = resource.RLIMIT_DATA if sys.platform.startswith("linux") else resource.RLIMIT_AS
        resource.setrlimit(memory, (limits.memory_mb * mb, limits.memory_mb * mb))
        resource.setrlimit(resource.RLIMIT_CPU, (limits.cpu_s, limits.cpu_s + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (limits.file_mb * mb, limits.file_mb * mb))
        resource.setrlimit(resource.RLIMIT_NOFILE, (limits.open_files, limits.open_files))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return apply


def _last_error() -> int:
    import ctypes

    getter: Callable[[], int] = getattr(ctypes, "get_last_error", lambda: 0)
    return getter()


class _WindowsJob:
    """Job Object de Windows: límites de memoria, CPU y procesos; al cerrarlo mueren todos."""

    def __init__(self, limits: Limits) -> None:
        import ctypes
        from ctypes import wintypes

        self._ctypes = ctypes
        kernel32 = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)  # noqa: B009
        self._k = kernel32

        class IoCounters(ctypes.Structure):
            _fields_ = [
                (n, ctypes.c_ulonglong)
                for n in (
                    "ReadOperationCount",
                    "WriteOperationCount",
                    "OtherOperationCount",
                    "ReadTransferCount",
                    "WriteTransferCount",
                    "OtherTransferCount",
                )
            ]

        class BasicLimit(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
                ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class ExtendedLimit(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimit),
                ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        self.handle = kernel32.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError(_last_error(), "CreateJobObjectW")
        info = ExtendedLimit()
        # PROCESS_TIME 0x2 | ACTIVE_PROCESS 0x8 | PROCESS_MEMORY 0x100 | KILL_ON_JOB_CLOSE 0x2000
        info.BasicLimitInformation.LimitFlags = 0x2 | 0x8 | 0x100 | 0x2000
        info.BasicLimitInformation.PerProcessUserTimeLimit = limits.cpu_s * 10_000_000
        info.BasicLimitInformation.ActiveProcessLimit = limits.processes
        info.ProcessMemoryLimit = limits.memory_mb * 1024 * 1024
        ok = kernel32.SetInformationJobObject(
            self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)
        )
        if not ok:
            raise OSError(_last_error(), "SetInformationJobObject")

    def assign(self, proc: subprocess.Popen[Any]) -> None:
        handle = self._ctypes.c_void_p(getattr(proc, "_handle"))  # noqa: B009
        if not self._k.AssignProcessToJobObject(self.handle, handle):
            raise OSError(_last_error(), "AssignProcessToJobObject")

    def terminate(self) -> None:
        self._k.TerminateJobObject(self.handle, 1)

    def close(self) -> None:
        if self.handle:
            self._k.CloseHandle(self.handle)
            self.handle = None


@dataclass
class SandboxedProcess:
    """Proceso en marcha dentro del sandbox (para el Process Manager)."""

    proc: subprocess.Popen[bytes]
    isolation: dict[str, Any]
    temp_dir: Path
    job: _WindowsJob | None = None

    def kill(self) -> None:
        kill_tree(self.proc, self.job)

    def cleanup(self) -> None:
        if self.job is not None:
            self.job.close()
            self.job = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)


def kill_tree(proc: subprocess.Popen[Any], job: _WindowsJob | None = None) -> None:
    if proc.poll() is not None:
        return
    if job is not None:
        job.terminate()
    elif sys.platform != "win32":
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(ProcessLookupError):
        proc.kill()


class SandboxManager:
    def __init__(self, base_dir: Path, *, redact: Callable[[str], str] | None = None) -> None:
        self.base_dir = base_dir
        self.redact = redact or (lambda text: text)

    def describe(self) -> dict[str, Any]:
        """Qué aislamiento hay de verdad en este equipo."""
        posix = os.name == "posix"
        return {
            "platform": sys.platform,
            "resources": "rlimit" if posix else "job_object" if os.name == "nt" else "none",
            "network_isolation": network_isolation_available(),
            "filesystem_isolation": False,
            "filesystem_note": "Sin aislamiento real del sistema de archivos: solo comprobación "
            "de rutas, directorio de trabajo restringido y directorio temporal propio",
            "env": "mínimo, sin variables STANLEY_* ni credenciales",
        }

    def _env(self, temp: Path, extra: Mapping[str, str] | None) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if k.upper() in ENV_KEEP}
        env.update(
            {
                "HOME": str(temp),
                "USERPROFILE": str(temp),
                "TMP": str(temp),
                "TEMP": str(temp),
                "TMPDIR": str(temp),
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONUTF8": "1",
                "PYTHONIOENCODING": "utf-8",
                "PIP_DISABLE_PIP_VERSION_CHECK": "1",
                "NO_COLOR": "1",
            }
        )
        for key, value in (extra or {}).items():
            if key.upper().startswith("STANLEY_"):
                continue  # los secretos de STANLEY nunca llegan al proceso
            env[key] = value
        return env

    def _prepare(
        self, argv: list[str], limits: Limits
    ) -> tuple[list[str], dict[str, Any], dict[str, Any]]:
        isolation: dict[str, Any] = {
            "limits": limits.as_dict(),
            "network_isolated": False,
            "filesystem_isolated": False,
            "resource_limits": "none",
        }
        kwargs: dict[str, Any] = {}
        if os.name == "posix":
            kwargs["start_new_session"] = True  # grupo propio: se mata el árbol completo
            kwargs["preexec_fn"] = _posix_limits(limits)
            isolation["resource_limits"] = "rlimit"
            if not limits.network and network_isolation_available():
                argv = [*_netns_prefix(shutil.which("unshare") or "unshare"), *argv]
                isolation["network_isolated"] = True
        elif os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            isolation["resource_limits"] = "job_object"
        if not limits.network and not isolation["network_isolated"]:
            isolation["network_note"] = "Este sistema no permite aislar la red: el proceso la tiene"
        return argv, kwargs, isolation

    def _spawn(
        self,
        argv: list[str],
        cwd: Path,
        limits: Limits,
        env: Mapping[str, str] | None,
        stdout: IO[bytes] | int,
    ) -> SandboxedProcess:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix="sbx-", dir=self.base_dir))
        full_argv, kwargs, isolation = self._prepare(argv, limits)
        job: _WindowsJob | None = None
        try:
            proc = subprocess.Popen(  # noqa: S603 - argv validado por CommandPolicy, sin shell
                full_argv,
                cwd=cwd,
                env=self._env(temp, env),
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=subprocess.STDOUT,
                **kwargs,
            )
        except OSError:
            shutil.rmtree(temp, ignore_errors=True)
            raise
        if os.name == "nt":
            try:
                job = _WindowsJob(limits)
                job.assign(proc)
            except OSError as exc:  # sin Job Object: se informa, no se finge
                isolation["resource_limits"] = "none"
                isolation["resource_note"] = f"No se pudo crear el Job Object: {exc}"
                job = None
        return SandboxedProcess(proc, isolation, temp, job)

    def run(
        self,
        argv: list[str],
        cwd: Path,
        *,
        limits: Limits | None = None,
        env: Mapping[str, str] | None = None,
        cancel: threading.Event | None = None,
        on_start: Callable[[SandboxedProcess], None] | None = None,
    ) -> SandboxResult:
        limits = limits or Limits()
        started = time.monotonic()
        handle = self._spawn(argv, cwd, limits, env, subprocess.PIPE)
        if on_start is not None:
            on_start(handle)
        chunks: list[bytes] = []
        reader = threading.Thread(
            target=_drain, args=(handle.proc, chunks), daemon=True, name="sandbox-output"
        )
        reader.start()
        timed_out = cancelled = False
        try:
            while handle.proc.poll() is None:
                if time.monotonic() - started > limits.timeout_s:
                    timed_out = True
                    handle.kill()
                    break
                if cancel is not None and cancel.is_set():
                    cancelled = True
                    handle.kill()
                    break
                time.sleep(0.02)
            handle.proc.wait(timeout=10)
            reader.join(timeout=10)
        finally:
            handle.kill()
            if handle.proc.stdout is not None:
                handle.proc.stdout.close()
            handle.cleanup()
        text = b"".join(chunks).decode("utf-8", "replace")
        if len(text) > MAX_OUTPUT:
            text = "[… salida recortada …]\n" + text[-MAX_OUTPUT:]
        return SandboxResult(
            returncode=handle.proc.returncode,
            output=self.redact(text),
            duration_s=round(time.monotonic() - started, 3),
            timed_out=timed_out,
            cancelled=cancelled,
            isolation={**handle.isolation, "temp_dir_removed": not handle.temp_dir.exists()},
        )

    def start(
        self,
        argv: list[str],
        cwd: Path,
        log: IO[bytes],
        *,
        limits: Limits | None = None,
        env: Mapping[str, str] | None = None,
    ) -> SandboxedProcess:
        """Proceso de larga duración (p. ej. un servidor) con su salida en ``log``."""
        return self._spawn(argv, cwd, limits or Limits(timeout_s=0, network=True), env, log)


def _drain(proc: subprocess.Popen[bytes], chunks: list[bytes]) -> None:
    if proc.stdout is None:
        return
    total = 0
    for block in iter(lambda: proc.stdout.read(65536) if proc.stdout else b"", b""):
        total += len(block)
        chunks.append(block)
        while total > MAX_OUTPUT * 4 and len(chunks) > 1:
            total -= len(chunks.pop(0))
