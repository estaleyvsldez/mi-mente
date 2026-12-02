"""Multilingual Engine: versiones por idioma con adaptación, no traducción literal.

Lo que hace en local, de verdad:
- versiones por idioma de un contenido (piezas hijas con su idioma) y sus pistas de
  subtítulos;
- **glosario** del proyecto: términos que no se traducen y traducciones fijadas, y su
  comprobación en un texto;
- **puntos de adaptación cultural** detectados en el original: monedas, unidades, formatos
  de fecha, expresiones hechas y referencias locales que hay que adaptar, no traducir;
- **legibilidad** de los subtítulos traducidos (caracteres por segundo: los idiomas se
  alargan de forma distinta).

La **traducción automática** necesita un modelo de texto en el MODEL ROUTER (hoy no hay
ninguno conectado). Mientras tanto se admite la traducción escrita por una persona, que se
comprueba igual.
"""

from __future__ import annotations

import re
from typing import Any

from stanley.media.platforms import HEURISTICS

LANGUAGES = {
    "es": "español",
    "en": "inglés",
    "pt": "portugués",
    "fr": "francés",
    "de": "alemán",
    "it": "italiano",
}
_CURRENCY = re.compile(r"(\$|€|£|¥|\b(?:USD|EUR|MXN|COP|ARS|CLP|GBP)\b|\bd[oó]lares?\b|\beuros?\b)")
_UNITS = re.compile(
    r"\b\d+(?:[.,]\d+)?\s?(km|kilómetros?|millas?|miles?|kg|kilos?|libras?|lbs?|°[CF]|grados)\b",
    re.IGNORECASE,
)
_DATES = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")
_IDIOMS_ES = (
    "pan comido",
    "en un abrir y cerrar de ojos",
    "estar en las nubes",
    "costar un ojo de la cara",
    "ponerse las pilas",
    "a otro perro con ese hueso",
    "meter la pata",
    "no hay tutía",
    "ser la leche",
    "dar en el clavo",
    "tomar el pelo",
)


def adaptation_points(text: str, source_language: str = "es") -> list[dict[str, str]]:
    """Elementos del original que exigen adaptación cultural (no traducción literal)."""
    out = []
    for m in _CURRENCY.finditer(text):
        out.append({"kind": "moneda", "text": m.group(0), "advice": "convertir o explicar"})
    for m in _UNITS.finditer(text):
        out.append({"kind": "unidad", "text": m.group(0), "advice": "sistema del público"})
    for m in _DATES.finditer(text):
        out.append({"kind": "fecha", "text": m.group(0), "advice": "dd/mm frente a mm/dd"})
    if source_language == "es":
        low = text.lower()
        out += [
            {"kind": "expresión", "text": idiom, "advice": "buscar un equivalente natural"}
            for idiom in _IDIOMS_ES
            if idiom in low
        ]
    return out


def glossary_check(
    translated: str, glossary: list[dict[str, str]], source: str = ""
) -> list[dict[str, str]]:
    """Comprueba que la traducción respeta el glosario.

    Cada entrada del glosario es ``{"term": …, "translation": …}``. Si ``translation`` está
    vacío, el término no se traduce.
    """
    problems = []
    low_t, low_s = translated.lower(), source.lower()
    for entry in glossary:
        term = entry.get("term", "").strip()
        expected = entry.get("translation", "").strip() or term
        if not term or (source and term.lower() not in low_s):
            continue
        if expected.lower() not in low_t:
            problems.append(
                {"term": term, "expected": expected, "issue": "no aparece como se fijó"}
            )
    return problems


def subtitle_readability(cues: list[dict[str, Any]]) -> dict[str, Any]:
    """Caracteres por segundo y longitud de línea de cada subtítulo."""
    cps_max, line_max = HEURISTICS["subtitle_cps_max"], HEURISTICS["subtitle_line_chars"]
    fast, long_lines = [], []
    for i, cue in enumerate(cues, 1):
        duration = max(0.001, cue["end"] - cue["start"])
        text = cue["text"].replace("\n", " ")
        cps = len(text) / duration
        if cps > cps_max:
            fast.append({"index": i, "cps": round(cps, 1), "text": text[:60]})
        if any(len(line) > line_max for line in cue["text"].split("\n")):
            long_lines.append({"index": i, "text": text[:60]})
    return {
        "cues": len(cues),
        "too_fast": fast,
        "long_lines": long_lines,
        "basis": f"≤ {cps_max} caracteres/s y ≤ {line_max} por línea (guías de subtitulado; "
        "heurística)",
    }


def length_ratio(source: str, translated: str) -> float | None:
    return round(len(translated) / len(source), 2) if source else None


def translation_status(router_available: bool) -> dict[str, Any]:
    return {
        "automatic": router_available,
        "note": "Traducción y adaptación con el modelo de texto del MODEL ROUTER"
        if router_available
        else "Sin modelo de texto conectado: la traducción automática está pendiente. Puedes "
        "escribir la traducción; se comprueba con el glosario y la legibilidad",
    }
