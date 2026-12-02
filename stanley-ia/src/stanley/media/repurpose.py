"""Content Repurposing: una pieza → versiones adaptadas a otras plataformas.

No es solo recortar. Para cada pieza derivada se adapta:
- **formato:** proporción y resolución de la plataforma de destino, recortando o con fondo
  desenfocado (``blur``) para no cortar la imagen;
- **duración:** se eligen fragmentos que caben en el límite de la plataforma;
- **mensaje:**
  - un hook propio al principio (texto en pantalla), a partir del título del fragmento;
  - subtítulos integrados, porque estos formatos se ven a menudo sin sonido (heurística);
  - un cierre con llamada a la acción;
- **texto de publicación:** título y descripción dentro de los límites de la plataforma, con
  hashtags y una CTA.

Los fragmentos salen de las secciones del guion (con sus tiempos) o los elige la persona. La
reescritura creativa con IA queda pendiente de un modelo de texto.
"""

from __future__ import annotations

from typing import Any

from stanley.media.platforms import PLATFORM_SPECS
from stanley.media.timeline import Timeline

TARGET_FORMATS = {
    "youtube_shorts": "short",
    "tiktok": "tiktok",
    "instagram_reels": "reel",
    "instagram_post": "post",
    "instagram_carousel": "carousel",
    "x": "post",
    "linkedin": "post",
    "facebook": "post",
}
CLIP_TARGETS = ("youtube_shorts", "tiktok", "instagram_reels")


class RepurposeError(ValueError):
    pass


def segments_from_script(
    sections: list[dict[str, Any]], max_seconds: float, *, offset: float = 0.0
) -> list[dict[str, Any]]:
    """Fragmentos candidatos: cada sección de desarrollo con sus tiempos estimados."""
    out, t = [], offset
    for s in sections:
        d = float(s.get("seconds_est") or 0)
        if s.get("type") == "section" and 5 <= d <= max_seconds:
            out.append(
                {
                    "start": round(t, 2),
                    "end": round(t + d, 2),
                    "title": s["heading"],
                    "text": s["text"],
                }
            )
        t += d
    return out


def caption(
    title: str, summary: str, hashtags: list[str], cta: str, platform: str
) -> dict[str, Any]:
    """Texto de publicación ajustado al límite de la plataforma (recorta el resumen)."""
    spec = PLATFORM_SPECS.get(platform, {})
    limit = spec.get("caption_max") or spec.get("description_max") or 2200
    tags = [h if h.startswith("#") else f"#{h}" for h in hashtags][: spec.get("hashtags_max", 30)]
    tail = "\n\n".join(x for x in (cta, " ".join(tags)) if x)
    room = limit - len(title) - len(tail) - 4
    body = summary if len(summary) <= room else summary[: max(0, room - 1)].rstrip() + "…"
    text = "\n\n".join(x for x in (title, body, tail) if x)
    title_max = spec.get("title_max")
    return {
        "title": title[: title_max - 1] + "…" if title_max and len(title) > title_max else title,
        "text": text,
        "chars": len(text),
        "limit": limit,
        "hashtags": tags,
        "truncated": body != summary,
    }


def clip_timeline(
    segment: dict[str, Any],
    source_asset_id: str,
    platform: str,
    *,
    hook: str,
    cta: str,
    subtitle_id: str | None,
    mode: str = "blur",
) -> Timeline:
    """Línea de tiempo vertical: fragmento + hook al inicio + CTA al final + subtítulos."""
    if platform not in CLIP_TARGETS:
        raise RepurposeError(f"Los clips se adaptan a: {CLIP_TARGETS}")
    spec = PLATFORM_SPECS[platform]
    width, height = spec["resolution"]
    duration = segment["end"] - segment["start"]
    limit = spec.get("max_seconds")
    if limit and duration > limit:
        raise RepurposeError(f"El fragmento dura {duration:.0f} s; el máximo es {limit} s")
    texts = [
        {
            "text": hook,
            "start": 0,
            "end": min(3.0, duration),
            "position": "top",
            "size": 64,
            "box": "#000000",
        }
    ]
    if cta and duration > 5:
        texts.append(
            {
                "text": cta,
                "start": duration - 2.5,
                "end": duration,
                "position": "center",
                "size": 60,
                "box": "#000000",
            }
        )
    return Timeline.model_validate(
        {
            "width": width,
            "height": height,
            "fps": 30,
            "video": [
                {
                    "asset_id": source_asset_id,
                    "in_s": segment["start"],
                    "out_s": segment["end"],
                    "fit": mode,
                }
            ],
            "texts": texts,
            "subtitles": {"subtitle_id": subtitle_id, "burn": True, "size": 14}
            if subtitle_id
            else None,
        }
    )


def carousel_slides(
    sections: list[dict[str, Any]], title: str, cta: str, limit: int = 10
) -> list[dict[str, str]]:
    """Diapositivas de un carrusel: portada, una por idea (titular + frase clave) y cierre."""
    slides = [{"title": title, "body": ""}]
    for s in sections:
        if s.get("type") != "section":
            continue
        first = s["text"].split(". ")[0].strip()
        slides.append({"title": s["heading"], "body": first[:160]})
        if len(slides) >= limit - 1:
            break
    slides.append({"title": cta or "Guárdalo para más tarde", "body": ""})
    return slides


def shift_cues(cues: list[dict[str, Any]], start: float, end: float) -> list[dict[str, Any]]:
    """Subtítulos del fragmento [start, end], llevados a tiempo 0."""
    out = []
    for c in cues:
        if c["end"] <= start or c["start"] >= end:
            continue
        out.append(
            {
                "start": round(max(0.0, c["start"] - start), 3),
                "end": round(min(end, c["end"]) - start, 3),
                "text": c["text"],
            }
        )
    return out
