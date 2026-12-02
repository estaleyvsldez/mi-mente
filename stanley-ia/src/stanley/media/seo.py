"""SEO & Discovery: comprobaciones medibles de títulos, descripciones, etiquetas, capítulos,
palabras clave, miniaturas y estructura.

Cada resultado declara su **base**:
- ``regla de la plataforma``: un límite publicado; si se incumple, la plataforma recorta,
  rechaza o ignora;
- ``heurística``: una práctica habitual, no una garantía.

No se garantizan posiciones ni visualizaciones. Los volúmenes de búsqueda necesitan una API
externa, hoy **pendiente**.
"""

from __future__ import annotations

import re
from itertools import pairwise
from typing import Any

from stanley.media.brand import contrast, rating
from stanley.media.platforms import HEURISTICS, spec

RULE = "regla de la plataforma"
HEUR = "heurística"
_TIMESTAMP = re.compile(r"^\s*((?:\d{1,2}:)?\d{1,2}:\d{2})\s+(.+)$", re.MULTILINE)
_HASHTAG = re.compile(r"(?<!\w)#\w+", re.UNICODE)


def _check(name: str, status: str, detail: str, basis: str) -> dict[str, str]:
    return {"check": name, "status": status, "detail": detail, "basis": basis}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def title_checks(title: str, keywords: list[str], platform: str) -> list[dict[str, str]]:
    s = spec(platform)
    out = []
    limit = s.get("title_max")
    if limit:
        ok = len(title) <= limit
        out.append(
            _check(
                "longitud del título",
                "ok" if ok else "fail",
                f"{len(title)} caracteres (máximo {limit})",
                RULE,
            )
        )
    visible = HEURISTICS["title_visible_chars"]
    if len(title) > visible:
        out.append(
            _check(
                "parte visible del título",
                "warn",
                f"Pasa de ~{visible} caracteres: el final puede cortarse en listas",
                HEUR,
            )
        )
    if keywords:
        first = keywords[0].lower()
        pos = _norm(title).find(first)
        status = "ok" if 0 <= pos <= 30 else ("warn" if pos > 30 else "fail")
        detail = (
            f"«{first}» aparece al principio"
            if status == "ok"
            else f"«{first}» aparece tarde"
            if pos > 30
            else f"La palabra clave principal «{first}» no está en el título"
        )
        out.append(_check("palabra clave en el título", status, detail, HEUR))
    letters = [c for c in title if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.6:
        out.append(_check("mayúsculas", "warn", "Casi todo en mayúsculas: se lee peor", HEUR))
    return out


def description_checks(
    description: str, keywords: list[str], platform: str, duration_s: float | None = None
) -> list[dict[str, str]]:
    s = spec(platform)
    out = []
    limit = s.get("description_max") or s.get("caption_max")
    if limit:
        ok = len(description) <= limit
        out.append(
            _check(
                "longitud del texto",
                "ok" if ok else "fail",
                f"{len(description)} caracteres (máximo {limit})",
                RULE,
            )
        )
    preview = HEURISTICS["description_preview_chars"]
    if keywords:
        head = _norm(description[:preview])
        found = [k for k in keywords[:3] if k.lower() in head]
        out.append(
            _check(
                "palabras clave al inicio",
                "ok" if found else "warn",
                f"En los primeros {preview} caracteres: {found or 'ninguna'}",
                HEUR,
            )
        )
    tags = _HASHTAG.findall(description)
    over = s.get("hashtags_ignored_over")
    if over and len(tags) > over:
        out.append(
            _check(
                "hashtags",
                "fail",
                f"{len(tags)} hashtags: con más de {over} la plataforma los ignora",
                RULE,
            )
        )
    hmax = s.get("hashtags_max")
    if hmax and len(tags) > hmax:
        out.append(_check("hashtags", "fail", f"{len(tags)} hashtags (máximo {hmax})", RULE))
    out += chapter_checks(description, platform, duration_s)
    return out


def _seconds(stamp: str) -> int:
    parts = [int(p) for p in stamp.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def chapter_checks(
    description: str, platform: str, duration_s: float | None
) -> list[dict[str, str]]:
    rules = spec(platform).get("chapters")
    stamps = [(_seconds(m.group(1)), m.group(2)) for m in _TIMESTAMP.finditer(description)]
    if not rules or not stamps:
        return []
    problems = []
    if stamps[0][0] != 0:
        problems.append(f"el primero debe ser {rules['first']}")
    if len(stamps) < rules["min_count"]:
        problems.append(f"hacen falta al menos {rules['min_count']}")
    if duration_s:
        beyond = [title for start, title in stamps if start >= duration_s]
        if beyond:
            problems.append(
                f"marcas posteriores al final del vídeo ({duration_s:.0f} s): {beyond[:3]}"
            )
            stamps = [(t, title) for t, title in stamps if t < duration_s]
    ends = [*(t for t, _ in stamps[1:]), int(duration_s) if duration_s else None]
    short = [
        title
        for (start, title), end in zip(stamps, ends, strict=True)
        if end is not None and end - start < rules["min_seconds"]
    ]
    if short:
        problems.append(f"capítulos de menos de {rules['min_seconds']} s: {short[:3]}")
    if any(b[0] <= a[0] for a, b in pairwise(stamps)):
        problems.append("las marcas deben ir en orden creciente")
    return [
        _check(
            "capítulos",
            "fail" if problems else "ok",
            "; ".join(problems) or f"{len(stamps)} capítulos válidos",
            RULE,
        )
    ]


def tag_checks(tags: list[str], platform: str) -> list[dict[str, str]]:
    limit = spec(platform).get("tags_total_max")
    out = []
    if limit:
        total = sum(len(t) for t in tags) + max(0, len(tags) - 1)
        out.append(
            _check(
                "etiquetas",
                "ok" if total <= limit else "fail",
                f"{total} caracteres en total (máximo {limit})",
                RULE,
            )
        )
    dupes = sorted({t for t in tags if [x.lower() for x in tags].count(t.lower()) > 1})
    if dupes:
        out.append(_check("etiquetas repetidas", "warn", ", ".join(dupes), HEUR))
    return out


def thumbnail_checks(
    meta: dict[str, Any],
    size: int,
    platform: str,
    *,
    text: str = "",
    colors: tuple[str, str] | None = None,
) -> list[dict[str, str]]:
    rules = spec(platform).get("thumbnail")
    out = []
    if rules:
        w, h = meta.get("width") or 0, meta.get("height") or 0
        rw, rh = rules["recommended"]
        out.append(
            _check(
                "resolución",
                "ok" if w >= rules["min_width"] else "fail",
                f"{w}×{h} (mínimo {rules['min_width']} de ancho; recomendado {rw}×{rh})",
                RULE,
            )
        )
        if h and abs(w / h - rw / rh) > 0.02:
            out.append(_check("proporción", "warn", f"{w}×{h} no es {rw}:{rh} (16:9)", RULE))
        out.append(
            _check(
                "tamaño del archivo",
                "ok" if size <= rules["max_bytes"] else "fail",
                f"{size / 1024 / 1024:.2f} MB (máximo {rules['max_bytes'] // 1024 // 1024} MB)",
                RULE,
            )
        )
    if text:
        n = len(text.split())
        limit = HEURISTICS["thumbnail_words_max"]
        out.append(
            _check(
                "texto de la miniatura",
                "ok" if n <= limit else "warn",
                f"{n} palabras (se leen mejor ≤ {limit} en tamaño pequeño)",
                HEUR,
            )
        )
    if colors:
        ratio = contrast(*colors)
        out.append(
            _check(
                "contraste del texto",
                "ok" if rating(ratio) != "insuficiente" else "fail",
                f"{ratio:.2f}:1 ({rating(ratio)}; texto grande WCAG AA ≥ 3:1)",
                "WCAG 2.x",
            )
        )
    return out


def structure_checks(sections: list[dict[str, Any]], keywords: list[str]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not sections:
        return out
    first_30 = []
    elapsed = 0.0
    for s in sections:
        if elapsed >= 30:
            break
        first_30.append(s["text"])
        elapsed += float(s.get("seconds_est") or 0)
    if keywords:
        found = keywords[0].lower() in _norm(" ".join(first_30))
        out.append(
            _check(
                "tema en los primeros 30 s",
                "ok" if found else "warn",
                f"«{keywords[0]}» {'se menciona' if found else 'no se menciona'} al principio",
                HEUR,
            )
        )
    out.append(
        _check(
            "hook",
            "ok" if sections[0]["type"] == "hook" else "warn",
            "Empieza con un hook" if sections[0]["type"] == "hook" else "No empieza con un hook",
            HEUR,
        )
    )
    return out


def summary(checks: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "ok": sum(c["status"] == "ok" for c in checks),
        "warn": sum(c["status"] == "warn" for c in checks),
        "fail": sum(c["status"] == "fail" for c in checks),
        "checks": checks,
        "note": "Comprobaciones medibles: no garantizan posiciones ni visualizaciones",
        "not_available": "Volumen de búsqueda y competencia por palabra clave: requiere una "
        "API externa (pendiente)",
    }
