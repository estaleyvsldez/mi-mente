"""Qué puede hacer de verdad este equipo: ffmpeg, sus filtros y códecs, voces y fuentes.

STANLEY MEDIA no anuncia una capacidad si la herramienta o el filtro que la hace posible no
está instalado. La detección solo ejecuta órdenes de lectura (``-version``, ``-filters``,
``-encoders``, ``fc-list``), sin shell y con límite de tiempo.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROBE_TIMEOUT_S = 15

# capacidad -> (filtros necesarios, códecs necesarios, descripción)
CAPABILITIES: dict[str, tuple[tuple[str, ...], tuple[str, ...], str]] = {
    "video_edit": (
        ("trim", "concat", "scale", "setpts"),
        ("libx264", "aac"),
        "Cortar, unir, redimensionar y cambiar la velocidad del vídeo",
    ),
    "transitions": (("xfade", "acrossfade"), (), "Transiciones entre clips"),
    "text_overlay": (("drawtext",), (), "Texto sobre vídeo e imágenes (libfreetype)"),
    "image_overlay": (("overlay",), (), "Imágenes sobre vídeo"),
    "burn_subtitles": (("subtitles",), (), "Subtítulos integrados en el vídeo (libass)"),
    "audio_processing": (
        ("loudnorm", "afftdn", "highpass", "atempo", "silencedetect"),
        (),
        "Normalizar, limpiar, cambiar tempo y detectar silencios",
    ),
    "audio_mp3": ((), ("libmp3lame",), "Exportar MP3"),
    "local_tts": (("flite",), (), "Síntesis de voz local con flite (solo voces en inglés)"),
    "thumbnails": (("drawtext", "scale", "pad"), ("png", "mjpeg"), "Componer miniaturas"),
    "webm": ((), ("libvpx-vp9", "libopus"), "Exportar WebM (VP9 + Opus)"),
}
FLITE_VOICES = ("kal", "slt", "awb", "rms", "kal16")  # voces incluidas en libflite (inglés)


@dataclass
class Toolbox:
    ffmpeg: str | None = None
    ffprobe: str | None = None
    version: str = ""
    filters: set[str] = field(default_factory=set)
    encoders: set[str] = field(default_factory=set)
    fonts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def available(self) -> bool:
        return bool(self.ffmpeg and self.ffprobe)

    def has(self, capability: str) -> bool:
        filters, codecs, _ = CAPABILITIES[capability]
        return self.available and set(filters) <= self.filters and set(codecs) <= self.encoders

    def missing(self, capability: str) -> list[str]:
        if not self.available:
            return ["ffmpeg/ffprobe"]
        filters, codecs, _ = CAPABILITIES[capability]
        return sorted((set(filters) - self.filters) | (set(codecs) - self.encoders))

    def font(self, preferred: list[str] | None = None) -> str | None:
        """Primera fuente instalada de las preferidas (o una de reserva conocida)."""
        wanted = [*(preferred or []), "DejaVu Sans", "Inter", "FreeSans", "Arial", "Segoe UI"]
        lower = {f.lower(): f for f in self.fonts}
        for name in wanted:
            if name.lower() in lower:
                return lower[name.lower()]
        return self.fonts[0] if self.fonts else None

    def font_file(self, preferred: list[str] | None = None) -> Path | None:
        """Archivo de una fuente real del sistema (para copiarla al proyecto y usarla con una
        ruta relativa: Windows no trae fontconfig y la política no admite rutas absolutas)."""
        fc_match = shutil.which("fc-match")
        if fc_match:
            for family in [*(preferred or []), "DejaVu Sans", "sans-serif"]:
                try:
                    found = _run([fc_match, "-f", "%{file}", family]).strip()
                except (OSError, subprocess.SubprocessError):
                    continue
                if found and Path(found).is_file():
                    return Path(found)
        for candidate in _system_font_candidates():
            if candidate.is_file():
                return candidate
        return None

    def describe(self) -> dict[str, Any]:
        return {
            "ffmpeg": self.ffmpeg is not None,
            "ffprobe": self.ffprobe is not None,
            "version": self.version,
            "capabilities": {
                name: {
                    "available": self.has(name),
                    "description": spec[2],
                    "missing": [] if self.has(name) else self.missing(name),
                }
                for name, spec in CAPABILITIES.items()
            },
            "voices": {
                "local": [f"flite:{v}" for v in FLITE_VOICES] if self.has("local_tts") else [],
                "note": "flite solo tiene voces en inglés",
            },
            "fonts": self.fonts[:200],
            "errors": self.errors,
        }


def _system_font_candidates() -> list[Path]:
    if sys.platform == "win32":
        fonts = Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts"
        return [fonts / name for name in ("arial.ttf", "segoeui.ttf", "calibri.ttf", "tahoma.ttf")]
    if sys.platform == "darwin":
        return [
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            Path("/Library/Fonts/Arial.ttf"),
            Path("/System/Library/Fonts/Helvetica.ttc"),
        ]
    return [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
    ]


def _run(argv: list[str]) -> str:
    result = subprocess.run(  # noqa: S603 - órdenes de solo lectura, sin shell, rutas fijas
        argv, capture_output=True, text=True, timeout=PROBE_TIMEOUT_S, check=False
    )
    return (result.stdout or "") + (result.stderr or "")


def _names(text: str, pattern: str) -> set[str]:
    return {m.group(1) for m in re.finditer(pattern, text, re.MULTILINE)}


def detect() -> Toolbox:
    box = Toolbox(ffmpeg=shutil.which("ffmpeg"), ffprobe=shutil.which("ffprobe"))
    if box.ffmpeg:
        try:
            first = _run([box.ffmpeg, "-hide_banner", "-version"]).splitlines()
            box.version = first[0].strip() if first else ""
            box.filters = _names(
                _run([box.ffmpeg, "-hide_banner", "-filters"]), r"^\s*[TSC.]{3}\s+(\w+)\s"
            )
            box.encoders = _names(
                _run([box.ffmpeg, "-hide_banner", "-encoders"]), r"^\s*[VASFXBD.]{6}\s+([\w-]+)\s"
            )
        except (OSError, subprocess.SubprocessError) as exc:
            box.errors.append(f"ffmpeg: {exc}")
    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            families = _run([fc_list, ":", "family"]).splitlines()
            box.fonts = sorted({f.split(",")[0].strip() for f in families if f.strip()})
        except (OSError, subprocess.SubprocessError) as exc:
            box.errors.append(f"fc-list: {exc}")
    return box


_lock = threading.Lock()
_cached: Toolbox | None = None


def toolbox(refresh: bool = False) -> Toolbox:
    global _cached  # caché del proceso: detectar cuesta ~0,2 s
    with _lock:
        if _cached is None or refresh:
            _cached = detect()
        return _cached
