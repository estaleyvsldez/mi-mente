"""Application Controller: abrir aplicaciones conocidas del equipo, con autorización.

Solo una lista cerrada de aplicaciones (editor, navegador, explorador de archivos, calculadora),
buscadas en el ``PATH`` del sistema. Abrir una aplicación actúa sobre el escritorio de la persona:
es **nivel 2** (aprobación previa). Sin escritorio (servidor, contenedor, sesión sin pantalla) se
informa como no disponible: no se simula.

**Pendiente (requiere infraestructura que no existe todavía):** controlar la interfaz de una
aplicación ya abierta (pulsar botones, escribir en sus ventanas). Eso exige automatización de la
interfaz gráfica y un modelo de visión; no está implementado.
"""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from typing import Any

from stanley.computer.errors import ActionError


@dataclass(frozen=True)
class AppSpec:
    id: str
    name: str
    candidates: dict[str, tuple[str, ...]]  # plataforma -> ejecutables posibles
    accepts_target: bool = True


APPS = {
    spec.id: spec
    for spec in (
        AppSpec(
            "editor",
            "Editor de código",
            {
                "win32": ("code", "notepad"),
                "linux": ("code", "gedit", "kate", "mousepad"),
                "darwin": ("code", "open"),
            },
        ),
        AppSpec(
            "navegador",
            "Navegador web",
            {
                "win32": ("msedge", "chrome", "firefox"),
                "linux": ("firefox", "chromium", "google-chrome", "xdg-open"),
                "darwin": ("open",),
            },
        ),
        AppSpec(
            "archivos",
            "Explorador de archivos",
            {"win32": ("explorer",), "linux": ("xdg-open", "nautilus"), "darwin": ("open",)},
        ),
        AppSpec(
            "calculadora",
            "Calculadora",
            {"win32": ("calc",), "linux": ("gnome-calculator", "kcalc"), "darwin": ()},
            accepts_target=False,
        ),
    )
}


def _platform() -> str:
    return "win32" if sys.platform == "win32" else "darwin" if sys.platform == "darwin" else "linux"


def display_available() -> tuple[bool, str]:
    if sys.platform in {"win32", "darwin"}:
        return True, ""
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return True, ""
    return False, "No hay escritorio gráfico (sin DISPLAY ni WAYLAND_DISPLAY)"


class ApplicationController:
    def describe(self) -> list[dict[str, Any]]:
        has_display, reason = display_available()
        result = []
        for spec in APPS.values():
            path = self._find(spec)
            available = has_display and path is not None
            why = reason if not has_display else "" if path else "No está instalada"
            result.append(
                {
                    "id": spec.id,
                    "name": spec.name,
                    "available": available,
                    "executable": os.path.basename(path) if path else None,
                    "reason": why,
                }
            )
        return result

    @staticmethod
    def _find(spec: AppSpec) -> str | None:
        for candidate in spec.candidates.get(_platform(), ()):
            found = shutil.which(candidate)
            if found:
                return found
        return None

    def command(self, app_id: str, target: str | None) -> list[str]:
        """``argv`` para abrir la aplicación (el lanzamiento lo hace el Process Manager)."""
        spec = APPS.get(app_id)
        if spec is None:
            raise ActionError(f"Aplicación desconocida: {app_id}", kind="denied")
        has_display, reason = display_available()
        if not has_display:
            raise ActionError(f"No disponible: {reason}", kind="unavailable")
        path = self._find(spec)
        if path is None:
            raise ActionError(f"{spec.name}: no está instalada en este equipo", kind="unavailable")
        if target and not spec.accepts_target:
            raise ActionError(f"{spec.name} no abre archivos ni direcciones", kind="fatal")
        return [path, target] if target else [path]
