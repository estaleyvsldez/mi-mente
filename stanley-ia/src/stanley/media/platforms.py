"""Especificaciones de cada plataforma, con su base declarada.

Cada valor indica si es una **regla de la plataforma** o una **convención/heurística** de
producción. Las reglas proceden de la documentación pública de cada plataforma según el
conocimiento de STANLEY y **no se han verificado en línea en esta sesión**: las plataformas
cambian sus límites. Por eso cada especificación lo indica y se puede actualizar.
"""

from __future__ import annotations

from typing import Any

VERIFICATION = "Según la documentación pública conocida; no verificado en línea en esta sesión"

PLATFORM_SPECS: dict[str, dict[str, Any]] = {
    "youtube": {
        "label": "YouTube (vídeo)",
        "aspect": "16:9",
        "resolution": (1920, 1080),
        "title_max": 100,
        "description_max": 5000,
        "tags_total_max": 500,
        "hashtags_ignored_over": 60,
        "thumbnail": {"recommended": (1280, 720), "min_width": 640, "max_bytes": 2 * 1024 * 1024},
        "chapters": {"first": "00:00", "min_count": 3, "min_seconds": 10},
        "source": "Centro de ayuda de YouTube (support.google.com/youtube)",
    },
    "youtube_shorts": {
        "label": "YouTube Shorts",
        "aspect": "9:16",
        "resolution": (1080, 1920),
        "max_seconds": 180,
        "title_max": 100,
        "description_max": 5000,
        "source": "Centro de ayuda de YouTube (support.google.com/youtube)",
    },
    "tiktok": {
        "label": "TikTok",
        "aspect": "9:16",
        "resolution": (1080, 1920),
        "caption_max": 2200,
        "source": "Centro de ayuda de TikTok (support.tiktok.com)",
    },
    "instagram_reels": {
        "label": "Instagram Reels",
        "aspect": "9:16",
        "resolution": (1080, 1920),
        "caption_max": 2200,
        "hashtags_max": 30,
        "source": "Centro de ayuda de Instagram (help.instagram.com)",
    },
    "instagram_post": {
        "label": "Instagram (publicación)",
        "aspect": "4:5",
        "resolution": (1080, 1350),
        "caption_max": 2200,
        "hashtags_max": 30,
        "source": "Centro de ayuda de Instagram (help.instagram.com)",
    },
    "instagram_carousel": {
        "label": "Instagram (carrusel)",
        "aspect": "4:5",
        "resolution": (1080, 1350),
        "caption_max": 2200,
        "hashtags_max": 30,
        "slides_max": 10,
        "source": "Centro de ayuda de Instagram (help.instagram.com)",
    },
    "facebook": {
        "label": "Facebook",
        "aspect": "16:9",
        "resolution": (1920, 1080),
        "source": "Servicio de ayuda de Facebook (facebook.com/help)",
    },
    "x": {
        "label": "X",
        "aspect": "16:9",
        "resolution": (1920, 1080),
        "caption_max": 280,
        "source": "Centro de ayuda de X (help.x.com); 280 caracteres en cuentas sin suscripción",
    },
    "linkedin": {
        "label": "LinkedIn",
        "aspect": "1:1",
        "resolution": (1080, 1080),
        "caption_max": 3000,
        "source": "Ayuda de LinkedIn (linkedin.com/help)",
    },
}

# Convenciones de producción (no son reglas de las plataformas)
HEURISTICS = {
    "title_visible_chars": 60,  # parte del título visible en muchas listas y resultados
    "description_preview_chars": 150,  # lo que se ve antes de «más»
    "thumbnail_words_max": 5,
    "subtitle_cps_max": 17,  # caracteres por segundo legibles (guías de subtitulado)
    "subtitle_line_chars": 42,
}


def spec(platform: str) -> dict[str, Any]:
    data = PLATFORM_SPECS.get(platform)
    if data is None:
        return {"label": platform, "note": "Sin especificación registrada"}
    return data | {"verification": VERIFICATION}


def aspect_ratio(text: str) -> float:
    w, h = (int(x) for x in text.split(":"))
    return w / h
