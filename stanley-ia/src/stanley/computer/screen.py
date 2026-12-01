"""Screen Analyzer: captura de pantalla y análisis **básico**, cuando la infraestructura lo
permite.

* **Windows:** captura con GDI (``ctypes``, sin dependencias) a un BMP de 24 bits.
* **Linux:** con una herramienta del sistema si hay escritorio (``grim`` en Wayland; ``scrot``,
  ``import`` de ImageMagick o ``gnome-screenshot`` en X11).
* **macOS:** ``screencapture``.

Análisis disponible sin modelos: tamaño, brillo medio y si la imagen está en blanco (BMP).
**Pendiente:** entender el contenido (texto, ventanas, botones) requiere un modelo de visión a
través del Model Router, que hoy no tiene proveedores conectados. No se inventa ese análisis.

Capturar la pantalla puede mostrar información privada: es **nivel 2** (aprobación previa) y la
imagen se guarda solo en el espacio de trabajo local.
"""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from stanley.computer.apps import display_available
from stanley.computer.errors import ActionError

# (herramienta, argumentos antes de la ruta de salida, solo Wayland)
LINUX_TOOLS: tuple[tuple[str, tuple[str, ...], bool], ...] = (
    ("grim", (), True),
    ("scrot", ("-o",), False),
    ("import", ("-window", "root"), False),
    ("gnome-screenshot", ("-f",), False),
)


def capture_method() -> tuple[str | None, str]:
    if sys.platform == "win32":
        return "gdi", ""
    if sys.platform == "darwin":
        return (
            ("screencapture", "") if shutil.which("screencapture") else (None, "Sin screencapture")
        )
    has_display, reason = display_available()
    if not has_display:
        return None, reason
    wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
    for name, _, needs_wayland in LINUX_TOOLS:
        if shutil.which(name) and (needs_wayland == wayland or not needs_wayland):
            return name, ""
    return None, "No hay ninguna herramienta de captura instalada (grim, scrot, import…)"


class ScreenAnalyzer:
    def describe(self) -> dict[str, Any]:
        method, reason = capture_method()
        return {
            "capture_available": method is not None,
            "method": method,
            "reason": reason,
            "analysis": ["tamaño", "brillo medio", "imagen en blanco"],
            "pending": "Comprensión del contenido: requiere un modelo de visión (Model Router)",
        }

    def capture(self, out_dir: Path) -> dict[str, Any]:
        method, reason = capture_method()
        if method is None:
            raise ActionError(f"Captura de pantalla no disponible: {reason}", kind="unavailable")
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        if method == "gdi":
            path = out_dir / f"pantalla-{stamp}.bmp"
            _capture_gdi(path)
        else:
            suffix = ".png"
            path = out_dir / f"pantalla-{stamp}{suffix}"
            argv = (
                ["screencapture", "-x", str(path)]
                if method == "screencapture"
                else [
                    *next((method, *args) for name, args, _ in LINUX_TOOLS if name == method),
                    str(path),
                ]
            )
            result = subprocess.run(  # noqa: S603 - herramienta del sistema, argumentos fijos
                argv, capture_output=True, timeout=30, check=False
            )
            if result.returncode != 0 or not path.is_file():
                raise ActionError(f"La captura falló ({method}): {result.stderr[:200]!r}")
        return {"path": str(path), "method": method, **self.analyze(path)}

    @staticmethod
    def analyze(path: Path) -> dict[str, Any]:
        data = path.read_bytes()
        info: dict[str, Any] = {"bytes": len(data)}
        if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
            info["width"], info["height"] = struct.unpack(">II", data[16:24])
            info["format"] = "png"
        elif data[:2] == b"BM" and len(data) >= 54:
            (offset,) = struct.unpack("<I", data[10:14])
            width, height = struct.unpack("<ii", data[18:26])
            info.update({"format": "bmp", "width": width, "height": abs(height)})
            pixels = data[offset:]
            sample = pixels[:: max(1, len(pixels) // 30000)]
            if sample:
                mean = sum(sample) / len(sample)
                info["mean_brightness"] = round(mean / 255, 3)
                info["blank"] = max(sample) - min(sample) < 3
        info["content_understanding"] = "pendiente: requiere un modelo de visión"
        return info


def _capture_gdi(path: Path) -> None:  # pragma: no cover - solo Windows con escritorio
    import ctypes

    windll = getattr(ctypes, "windll", None)
    if windll is None:
        raise ActionError("GDI solo existe en Windows", kind="unavailable")
    user32, gdi32 = windll.user32, windll.gdi32
    width, height = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    if width <= 0 or height <= 0:
        raise ActionError("No hay escritorio visible", kind="unavailable")
    screen_dc = user32.GetDC(None)
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    try:
        gdi32.SelectObject(mem_dc, bitmap)
        if not gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc, 0, 0, 0x00CC0020):
            raise ActionError("BitBlt falló: la sesión no tiene escritorio interactivo")
        row = (width * 3 + 3) & ~3
        size = row * height
        header = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, size, 0, 0, 0, 0)
        buffer = ctypes.create_string_buffer(size)
        info = ctypes.create_string_buffer(header + b"\x00" * 4)
        if not gdi32.GetDIBits(mem_dc, bitmap, 0, height, buffer, info, 0):
            raise ActionError("GetDIBits falló")
        file_header = struct.pack("<2sIHHI", b"BM", 54 + size, 0, 0, 54)
        path.write_bytes(file_header + header + buffer.raw)
    finally:
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)
