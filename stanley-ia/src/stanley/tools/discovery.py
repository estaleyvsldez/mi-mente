"""Detección real de herramientas instaladas.

Para cada ejecutable candidato se busca en el ``PATH`` y se ejecuta su comando de versión **sin
shell**, con tiempo límite y sin entrada estándar. Una herramienta solo se considera disponible si
responde correctamente; si se encuentra pero falla, se marca como rota (``broken``) y se prueba el
siguiente candidato (por ejemplo, el alias ``python3`` de la Microsoft Store en Windows).

Las herramientas que son módulos de Python se detectan en el intérprete que ejecuta STANLEY.
"""

from __future__ import annotations

import importlib
import importlib.util
import re
import shutil
import subprocess
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from enum import StrEnum
from importlib import metadata
from typing import Any

from stanley.tools.spec import ToolSpec

_NOISE_PREFIXES = ("Picked up ",)  # p. ej. avisos de JAVA_TOOL_OPTIONS


class ToolState(StrEnum):
    AVAILABLE = "available"
    BROKEN = "broken"
    MISSING = "missing"


@dataclass(frozen=True)
class ToolStatus:
    tool_id: str
    state: ToolState
    path: str | None = None
    version: str | None = None
    detail: str = ""

    @property
    def available(self) -> bool:
        return self.state is ToolState.AVAILABLE

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["state"] = self.state.value
        return data


def _extract_version(output: str, pattern: str) -> str | None:
    regex = re.compile(pattern)
    for line in output.splitlines():
        if line.startswith(_NOISE_PREFIXES):
            continue
        match = regex.search(line)
        if match:
            return match.group(1)
    return None


class ToolDiscovery:
    def __init__(
        self, *, search_path: str | None = None, timeout: float = 10.0, max_workers: int = 6
    ) -> None:
        self.search_path = search_path
        self.timeout = timeout
        self.max_workers = max_workers

    def probe(self, spec: ToolSpec) -> ToolStatus:
        if spec.python_module:
            return self._probe_module(spec)
        return self._probe_executables(spec)

    def probe_all(self, specs: Iterable[ToolSpec]) -> dict[str, ToolStatus]:
        spec_list = list(specs)
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            statuses = list(pool.map(self.probe, spec_list))
        return {status.tool_id: status for status in statuses}

    # --- ejecutables --------------------------------------------------------------------------
    def _probe_executables(self, spec: ToolSpec) -> ToolStatus:
        broken: ToolStatus | None = None
        for name in spec.executables:
            path = shutil.which(name, path=self.search_path)
            if path is None:
                continue
            status = self._check_executable(spec, path)
            if status.available:
                return status
            broken = broken or status
        return broken or ToolStatus(spec.id, ToolState.MISSING, detail="no está en el PATH")

    def _check_executable(self, spec: ToolSpec, path: str) -> ToolStatus:
        if not spec.version_args:
            return ToolStatus(spec.id, ToolState.AVAILABLE, path, None, "sin comando de versión")
        try:
            completed = subprocess.run(  # noqa: S603 - ejecutable localizado, sin shell
                [path, *spec.version_args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                stdin=subprocess.DEVNULL,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return ToolStatus(spec.id, ToolState.BROKEN, path, None, "tiempo agotado")
        except OSError as exc:
            return ToolStatus(spec.id, ToolState.BROKEN, path, None, f"no se pudo ejecutar: {exc}")
        output = f"{completed.stdout}\n{completed.stderr}"
        version = _extract_version(output, spec.version_pattern)
        if version is not None:
            return ToolStatus(spec.id, ToolState.AVAILABLE, path, version)
        detail = f"código de salida {completed.returncode} sin versión reconocible"
        return ToolStatus(spec.id, ToolState.BROKEN, path, None, detail)

    # --- módulos de Python --------------------------------------------------------------------
    def _probe_module(self, spec: ToolSpec) -> ToolStatus:
        module = spec.python_module or ""
        try:
            found = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            return ToolStatus(spec.id, ToolState.MISSING, detail=f"módulo {module!r} no instalado")
        version: str | None
        try:
            if spec.version_attr:
                version = str(getattr(importlib.import_module(module), spec.version_attr))
            else:
                version = metadata.version(module)
        except (metadata.PackageNotFoundError, AttributeError, ImportError):
            version = None  # módulo de la biblioteca estándar sin versión propia
        return ToolStatus(spec.id, ToolState.AVAILABLE, f"python:{module}", version)
