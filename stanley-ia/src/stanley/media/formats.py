"""Formatos permitidos, identificados por su **contenido** (firma), no por el nombre.

Cada tipo tiene un tamaño máximo. Los archivos de audio, vídeo e imagen se comprueban además
con ffprobe antes de aceptarlos (lo hace la biblioteca de recursos).

No se aceptan SVG (pueden llevar scripts), ejecutables ni documentos con macros.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MB = 1024 * 1024


class FormatError(ValueError):
    pass


@dataclass(frozen=True)
class Format:
    kind: str  # video|audio|image|subtitle|text|font
    ext: str
    mime: str
    max_bytes: int


FORMATS = {
    "mp4": Format("video", ".mp4", "video/mp4", 2048 * MB),
    "mov": Format("video", ".mov", "video/quicktime", 2048 * MB),
    "webm": Format("video", ".webm", "video/webm", 2048 * MB),
    "mkv": Format("video", ".mkv", "video/x-matroska", 2048 * MB),
    "avi": Format("video", ".avi", "video/x-msvideo", 2048 * MB),
    "wav": Format("audio", ".wav", "audio/wav", 1024 * MB),
    "mp3": Format("audio", ".mp3", "audio/mpeg", 500 * MB),
    "m4a": Format("audio", ".m4a", "audio/mp4", 500 * MB),
    "ogg": Format("audio", ".ogg", "audio/ogg", 500 * MB),
    "flac": Format("audio", ".flac", "audio/flac", 1024 * MB),
    "png": Format("image", ".png", "image/png", 50 * MB),
    "jpg": Format("image", ".jpg", "image/jpeg", 50 * MB),
    "webp": Format("image", ".webp", "image/webp", 50 * MB),
    "gif": Format("image", ".gif", "image/gif", 50 * MB),
    "srt": Format("subtitle", ".srt", "application/x-subrip", 5 * MB),
    "vtt": Format("subtitle", ".vtt", "text/vtt", 5 * MB),
    "txt": Format("text", ".txt", "text/plain", 5 * MB),
    "md": Format("text", ".md", "text/markdown", 5 * MB),
    "ttf": Format("font", ".ttf", "font/ttf", 30 * MB),
    "otf": Format("font", ".otf", "font/otf", 30 * MB),
}
_BMFF_AUDIO = (b"M4A ", b"M4B ")
_BMFF_QT = (b"qt  ",)


def _bmff(head: bytes) -> str | None:
    if head[4:8] != b"ftyp":
        return None
    brand = head[8:12]
    if brand in _BMFF_AUDIO:
        return "m4a"
    if brand in _BMFF_QT:
        return "mov"
    return "mp4"


def _riff(head: bytes) -> str | None:
    if head[:4] != b"RIFF":
        return None
    return {b"WAVE": "wav", b"AVI ": "avi", b"WEBP": "webp"}.get(head[8:12])


def _ebml(head: bytes) -> str | None:
    if head[:4] != b"\x1a\x45\xdf\xa3":
        return None
    return "webm" if b"webm" in head[:64] else "mkv"


def _mp3(head: bytes) -> str | None:
    if head[:3] == b"ID3" or (head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    return None


_SIMPLE = (
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpg"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
    (b"OggS", "ogg"),
    (b"fLaC", "flac"),
    (b"\x00\x01\x00\x00", "ttf"),
    (b"OTTO", "otf"),
)


_NOT_TEXT = re.compile(r"^\s*(<\?xml|<svg|<!doctype|<html|<script|%PDF|\{\\rtf)", re.IGNORECASE)


def _text(data: bytes, ext: str) -> str | None:
    """Texto UTF-8 sin bytes nulos y con extensión de texto (srt/vtt/txt/md).

    Un SVG, HTML, XML, PDF o RTF no es «texto»: se rechaza aunque sea legible.
    """
    if b"\x00" in data[:65536]:
        return None
    try:
        text = data[:65536].decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    if _NOT_TEXT.match(text):
        return None
    if text.lstrip().startswith("WEBVTT"):
        return "vtt"
    return ext if ext in ("srt", "vtt", "txt", "md") else None


def sniff(data: bytes, filename: str = "") -> Format:
    """Formato real del archivo, o ``FormatError`` si no es de un tipo permitido."""
    if not data:
        raise FormatError("El archivo está vacío")
    head = data[:64]
    found = _bmff(head) or _riff(head) or _ebml(head)
    if found is None:
        found = next((name for magic, name in _SIMPLE if head.startswith(magic)), None)
    if found is None:
        found = _mp3(head) if len(head) > 1 else None
    if found is None:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        found = _text(data, ext)
    if found is None:
        raise FormatError(
            "Formato no permitido o no reconocido por su contenido. Se aceptan: "
            + ", ".join(sorted(FORMATS))
        )
    fmt = FORMATS[found]
    if len(data) > fmt.max_bytes:
        raise FormatError(f"{found.upper()} supera el máximo de {fmt.max_bytes // MB} MB")
    return fmt


_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_stem(filename: str) -> str:
    """Nombre base seguro: sin rutas, sin extensión, solo ASCII y caracteres inocuos."""
    base = filename.replace("\\", "/").rsplit("/", 1)[-1]
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    stem = base.rsplit(".", 1)[0] if "." in base else base
    return _UNSAFE.sub("-", stem).strip(" .-")[:80] or "archivo"


def safe_name(filename: str, fmt: Format) -> str:
    """Nombre de archivo seguro con la extensión **real** (la del contenido)."""
    return f"{safe_stem(filename)}{fmt.ext}"


def slug(text: str, limit: int = 60) -> str:
    value = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:limit] or "proyecto"
