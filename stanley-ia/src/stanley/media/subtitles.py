"""Subtitle Engine: SRT/VTT, validación, edición, sincronización y legibilidad.

Las pistas de subtítulos tienen tres orígenes posibles:
- **importados** (SRT/VTT existentes);
- **escritos o corregidos** a mano;
- **sincronizados desde una narración real**:
  - el texto del guion se reparte en cues proporcionalmente a su longitud dentro de la
    duración **medida** del audio;
  - los cortes entre párrafos se ajustan a los **silencios detectados** con ffmpeg
    (``silencedetect``);
  - el resultado es una estimación revisable y se marca así.

La **transcripción automática** (voz → texto) necesita Whisper u otro proveedor de STT, hoy
**pendiente**.
"""

from __future__ import annotations

import re
from itertools import pairwise
from typing import Any

from stanley.media.platforms import HEURISTICS

_SRT_TIME = r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})"
_ARROW = re.compile(rf"{_SRT_TIME}\s*-->\s*{_SRT_TIME}")
_VTT_SHORT = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{3})"
)
_TAGS = re.compile(r"<[^>]{1,40}>")


class SubtitleError(ValueError):
    pass


def _secs(h: str | None, m: str, s: str, ms: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse(text: str) -> list[dict[str, Any]]:
    """SRT o VTT → cues ``{start, end, text}`` (segundos). Quita etiquetas de estilo."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    blocks = re.split(r"\n\s*\n", text.strip())
    cues: list[dict[str, Any]] = []
    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip()]
        for i, line in enumerate(lines):
            m = _ARROW.search(line) or _VTT_SHORT.search(line)
            if m:
                g = m.groups()
                start, end = _secs(*g[0:4]), _secs(*g[4:8])
                body = "\n".join(_TAGS.sub("", ln).strip() for ln in lines[i + 1 :]).strip()
                if body:
                    cues.append({"start": start, "end": end, "text": body})
                break
    if not cues:
        raise SubtitleError("No se encontró ningún subtítulo válido (formato SRT o VTT)")
    return cues


def validate(cues: list[dict[str, Any]]) -> list[str]:
    problems = []
    for i, c in enumerate(cues, 1):
        if c["end"] <= c["start"]:
            problems.append(f"#{i}: termina antes de empezar")
        if c["start"] < 0:
            problems.append(f"#{i}: tiempo negativo")
        if not str(c["text"]).strip():
            problems.append(f"#{i}: texto vacío")
    for i, (a, b) in enumerate(pairwise(cues), 1):
        if b["start"] < a["end"] - 0.001:
            problems.append(f"#{i} y #{i + 1} se solapan")
        if b["start"] < a["start"]:
            problems.append(f"#{i + 1} no está en orden")
    return problems


def _stamp(seconds: float, sep: str) -> str:
    ms = round(seconds * 1000)
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(cues: list[dict[str, Any]]) -> str:
    return "".join(
        f"{i}\n{_stamp(c['start'], ',')} --> {_stamp(c['end'], ',')}\n{c['text']}\n\n"
        for i, c in enumerate(cues, 1)
    )


def to_vtt(cues: list[dict[str, Any]]) -> str:
    body = "".join(
        f"{_stamp(c['start'], '.')} --> {_stamp(c['end'], '.')}\n{c['text']}\n\n" for c in cues
    )
    return "WEBVTT\n\n" + body


def shift(cues: list[dict[str, Any]], seconds: float) -> list[dict[str, Any]]:
    return [
        c | {"start": max(0.0, c["start"] + seconds), "end": max(0.0, c["end"] + seconds)}
        for c in cues
    ]


def wrap(text: str, width: int | None = None) -> list[str]:
    """Parte un texto en líneas de como máximo ``width`` caracteres, sin cortar palabras."""
    width = width or HEURISTICS["subtitle_line_chars"]
    lines, current = [], ""
    for word in text.split():
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines


def chunks(paragraph: str, width: int | None = None, max_lines: int = 2) -> list[str]:
    """Bloques de subtítulo (hasta ``max_lines`` líneas), cortando en frases si se puede."""
    out = []
    sentences = re.split(r"(?<=[.!?¿¡;:])\s+", paragraph.strip())
    for sentence in sentences:
        lines = wrap(sentence, width)
        for i in range(0, len(lines), max_lines):
            out.append("\n".join(lines[i : i + max_lines]))
    return [c for c in out if c.strip()]


def from_narration(
    paragraphs: list[str],
    duration_s: float,
    silences: list[dict[str, float]] | None = None,
    *,
    lead_in: float = 0.0,
) -> list[dict[str, Any]]:
    """Cues sincronizados con una narración real (duración medida y silencios detectados).

    Cada párrafo ocupa el tramo entre silencios que le corresponde. Si los silencios no
    coinciden con el número de párrafos, se reparte todo por longitud de texto.
    """
    paragraphs = [p.strip() for p in paragraphs if p.strip()]
    if not paragraphs or duration_s <= 0:
        return []
    spans = _paragraph_spans(paragraphs, duration_s, silences or [], lead_in)
    cues = []
    for paragraph, (start, end) in zip(paragraphs, spans, strict=True):
        blocks = chunks(paragraph)
        total = sum(len(b) for b in blocks) or 1
        t = start
        for block in blocks:
            d = (end - start) * len(block) / total
            cues.append({"start": round(t, 3), "end": round(t + d, 3), "text": block})
            t += d
    return cues


def _paragraph_spans(
    paragraphs: list[str], duration: float, silences: list[dict[str, float]], lead_in: float
) -> list[tuple[float, float]]:
    inner = [s for s in silences if lead_in < s["start"] and s["end"] < duration - 0.05]
    if len(inner) >= len(paragraphs) - 1 and len(paragraphs) > 1:
        # los N-1 silencios más largos separan los párrafos
        cuts = sorted(
            sorted(inner, key=lambda s: -(s["end"] - s["start"]))[: len(paragraphs) - 1],
            key=lambda s: s["start"],
        )
        starts = [lead_in, *[c["end"] for c in cuts]]
        ends = [*[c["start"] for c in cuts], duration]
        return list(zip(starts, ends, strict=True))
    total = sum(len(p) for p in paragraphs)
    spans, t = [], lead_in
    for p in paragraphs:
        d = (duration - lead_in) * len(p) / total
        spans.append((t, t + d))
        t += d
    return spans


def parse_silences(ffmpeg_output: str) -> list[dict[str, float]]:
    """Silencios de la salida de ``silencedetect`` (inicio, fin, duración)."""
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", ffmpeg_output)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", ffmpeg_output)]
    return [
        {"start": max(0.0, s), "end": e, "duration": round(e - max(0.0, s), 3)}
        for s, e in zip(starts, ends, strict=False)
    ]
