"""Script Engine: guiones estructurados por formato, duración y tono.

Sin modelo de texto conectado, el guion se **construye** con los puntos que aporta la persona y
con conectores según el tono. STANLEY no inventa contenido de relleno:
- si los puntos no alcanzan la duración objetivo, el guion dice cuánto falta y dónde;
- un hook basado en un dato usa solo **hechos registrados con su fuente**, y los cita.

Con un modelo de escritura en el MODEL ROUTER, el texto de cada sección puede redactarse con IA.
Cada cifra del resultado se comprueba contra los datos aportados.

Duraciones y velocidades son **convenciones de producción** configurables, no reglas de las
plataformas:
- el ritmo de locución estimado (palabras por minuto) se recalibra con la duración real
  medida de una narración.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# formato -> (segundos objetivo por defecto, palabras por minuto, máx. segundos del hook)
FORMAT_SPECS: dict[str, dict[str, Any]] = {
    "youtube": {"seconds": 480, "wpm": 150, "hook_s": 15, "label": "Vídeo de YouTube"},
    "short": {"seconds": 45, "wpm": 165, "hook_s": 3, "label": "YouTube Shorts"},
    "tiktok": {"seconds": 45, "wpm": 165, "hook_s": 3, "label": "TikTok"},
    "reel": {"seconds": 30, "wpm": 165, "hook_s": 3, "label": "Instagram Reels"},
    "narration": {"seconds": 120, "wpm": 140, "hook_s": 10, "label": "Narración"},
    "documentary": {"seconds": 900, "wpm": 135, "hook_s": 30, "label": "Documental"},
    "tutorial": {"seconds": 600, "wpm": 145, "hook_s": 15, "label": "Tutorial"},
    "ad": {"seconds": 30, "wpm": 160, "hook_s": 3, "label": "Publicidad"},
    "podcast": {"seconds": 1800, "wpm": 155, "hook_s": 30, "label": "Podcast"},
    "educational": {"seconds": 360, "wpm": 140, "hook_s": 15, "label": "Contenido educativo"},
}
TONES = ("informativo", "cercano", "entusiasta", "serio", "humoristico", "inspirador", "didactico")

_PHRASES: dict[str, dict[str, list[str]]] = {
    "es": {
        "intro": ["Hoy vamos a ver {title}.", "En este vídeo: {title}."],
        "transition": [
            "Vamos con lo siguiente: {next}.",
            "Ahora, {next}.",
            "Siguiente punto: {next}.",
        ],
        "conclusion": ["En resumen: {summary}.", "Repasemos: {summary}."],
        "hook_question": ["¿{question}?"],
        "hook_promise": ["En {minutes} vas a ver {title}."],
        "hook_problem": ["Si te cuesta {problem}, esto es para ti."],
        "hook_fact": ["{fact} (fuente: {source})."],
    },
    "en": {
        "intro": ["Today we're looking at {title}.", "In this video: {title}."],
        "transition": ["Next up: {next}.", "Now, {next}.", "Moving on: {next}."],
        "conclusion": ["To sum up: {summary}.", "Let's recap: {summary}."],
        "hook_question": ["{question}?"],
        "hook_promise": ["In {minutes} you'll see {title}."],
        "hook_problem": ["If you struggle with {problem}, this is for you."],
        "hook_fact": ["{fact} (source: {source})."],
    },
}
_TONE_OPENERS = {
    "es": {
        "cercano": "Oye, ",
        "entusiasta": "¡Atención! ",
        "humoristico": "Spoiler: ",
        "inspirador": "Imagina esto: ",
        "didactico": "Paso a paso: ",
    },
    "en": {
        "cercano": "Hey, ",
        "entusiasta": "Listen up! ",
        "humoristico": "Spoiler: ",
        "inspirador": "Imagine this: ",
        "didactico": "Step by step: ",
    },
}


class ScriptError(ValueError):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid")
    heading: str = Field(min_length=1, max_length=200)
    text: str = Field(default="", max_length=20_000)
    visual: str = Field(default="", max_length=1000)


class ScriptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: str
    title: str = Field(min_length=2, max_length=300)
    audience: str = Field(default="", max_length=500)
    tone: str = "informativo"
    language: Literal["es", "en"] = "es"
    target_seconds: int | None = Field(default=None, ge=5, le=4 * 3600)
    hook: Literal["question", "promise", "problem", "fact", "none"] = "promise"
    hook_text: str = Field(default="", max_length=500)  # pregunta o problema, en sus palabras
    fact_ids: list[str] = Field(default_factory=list, max_length=20)
    points: list[Point] = Field(min_length=1, max_length=40)
    cta: str = Field(default="", max_length=500)
    wpm: int | None = Field(default=None, ge=80, le=260)  # calibrado con narraciones reales


def words(text: str) -> int:
    return len(re.findall(r"\w+", text))


def _seconds(text: str, wpm: int) -> float:
    return round(words(text) * 60 / wpm, 1)


def _pick(options: list[str], seed: int) -> str:
    return options[seed % len(options)]


def build(data: ScriptIn, facts: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Guion por plantilla. ``facts``: id → hecho con su fuente (de la investigación)."""
    if data.format not in FORMAT_SPECS:
        raise ScriptError(f"Formato desconocido. Opciones: {sorted(FORMAT_SPECS)}")
    if data.tone not in TONES:
        raise ScriptError(f"Tono desconocido. Opciones: {TONES}")
    spec = FORMAT_SPECS[data.format]
    wpm = data.wpm or spec["wpm"]
    target = data.target_seconds or spec["seconds"]
    lang = _PHRASES[data.language]
    sections: list[dict[str, Any]] = []
    warnings: list[str] = []

    def add(kind: str, text: str, heading: str = "", **extra: Any) -> None:
        sections.append(
            {
                "id": f"s{len(sections) + 1}",
                "type": kind,
                "heading": heading,
                "text": text.strip(),
                "words": words(text),
                "seconds_est": _seconds(text, wpm),
                **extra,
            }
        )

    hook = _hook(data, facts, lang, target, warnings)
    if hook:
        add("hook", hook["text"], sources=hook.get("sources", []))
        if sections[-1]["seconds_est"] > spec["hook_s"]:
            warnings.append(
                f"El hook dura ~{sections[-1]['seconds_est']} s; en {spec['label']} conviene "
                f"≤ {spec['hook_s']} s (convención de producción)"
            )
    if data.format not in ("short", "tiktok", "reel", "ad"):
        add("intro", _pick(lang["intro"], len(data.title)).format(title=data.title))
    _body(data, lang, add, warnings)
    opener = _TONE_OPENERS[data.language].get(data.tone, "")
    if opener and sections and sections[0]["type"] == "hook":
        sections[0]["text"] = opener + sections[0]["text"]
    total = round(sum(s["seconds_est"] for s in sections), 1)
    _budget(total, target, wpm, sections, warnings)
    return {
        "format": data.format,
        "format_label": spec["label"],
        "title": data.title,
        "tone": data.tone,
        "language": data.language,
        "target_seconds": target,
        "estimated_seconds": total,
        "words": sum(s["words"] for s in sections),
        "wpm": wpm,
        "wpm_basis": "calibrado con una narración real" if data.wpm else "convención por formato",
        "sections": sections,
        "warnings": warnings,
        "origin": "template",
        "note": "Estructura y conectores automáticos; el contenido de cada punto es el aportado",
    }


def _body(
    data: ScriptIn,
    lang: dict[str, list[str]],
    add: Callable[..., None],
    warnings: list[str],
) -> None:
    """Puntos con sus transiciones, conclusión y llamada a la acción."""
    for i, point in enumerate(data.points):
        if i:
            add("transition", _pick(lang["transition"], i).format(next=point.heading.lower()))
        if not point.text.strip():
            warnings.append(f"El punto «{point.heading}» no tiene texto: escríbelo (no se rellena)")
        add(
            "section",
            point.text,
            heading=point.heading,
            visual_notes=point.visual or f"B-roll o gráfico sobre «{point.heading}»",
            on_screen_text=" ".join(point.heading.split()[:6]),
        )
    summary = ", ".join(p.heading.lower() for p in data.points[:4])
    add("conclusion", _pick(lang["conclusion"], len(summary)).format(summary=summary))
    if data.cta:
        add("cta", data.cta)
    else:
        warnings.append("Sin llamada a la acción: define una (o la de la voz de marca)")


def _hook(
    data: ScriptIn,
    facts: dict[str, dict[str, Any]],
    lang: dict[str, list[str]],
    target: int,
    warnings: list[str],
) -> dict[str, Any] | None:
    if data.hook == "none":
        return None
    if data.hook == "fact":
        usable = [facts[i] for i in data.fact_ids if i in facts]
        usable = [f for f in usable if f.get("source") and f.get("verification") == "verificado"]
        if not usable:
            warnings.append(
                "Hook de dato descartado: no hay ningún hecho verificado con fuente; se usa una "
                "promesa"
            )
            return _hook(data.model_copy(update={"hook": "promise"}), facts, lang, target, [])
        fact = usable[0]
        source = fact["source"]
        label = source.get("title", "")
        if source.get("published"):
            label = f"{label}, {source['published']}"
        return {
            "text": lang["hook_fact"][0].format(fact=fact["text"].rstrip("."), source=label),
            "sources": [fact["id"]],
        }
    if data.hook in ("question", "problem") and not data.hook_text.strip():
        warnings.append("Para un hook de pregunta o problema, escribe la pregunta o el problema")
        return _hook(data.model_copy(update={"hook": "promise"}), facts, lang, target, [])
    if data.hook == "question":
        return {"text": lang["hook_question"][0].format(question=data.hook_text.strip(" ¿?"))}
    if data.hook == "problem":
        return {"text": lang["hook_problem"][0].format(problem=data.hook_text.strip())}
    minutes = _duration_label(target, data.language)
    # El título se usa tal cual: pasarlo a minúsculas estropearía los nombres propios
    return {"text": lang["hook_promise"][0].format(minutes=minutes, title=data.title)}


def _duration_label(seconds: int, language: str) -> str:
    if seconds < 90:
        return f"{seconds} segundos" if language == "es" else f"{seconds} seconds"
    minutes = round(seconds / 60)
    return f"{minutes} minutos" if language == "es" else f"{minutes} minutes"


def _budget(
    total: float, target: int, wpm: int, sections: list[dict[str, Any]], warnings: list[str]
) -> None:
    gap = target - total
    tolerance = max(3.0, 0.15 * target)
    if gap > tolerance:
        missing = round(gap * wpm / 60)
        thinnest = sorted(
            (s for s in sections if s["type"] == "section"), key=lambda s: s["words"]
        )[:2]
        where = ", ".join(f"«{s['heading']}»" for s in thinnest)
        warnings.append(
            f"Faltan ~{round(gap)} s (~{missing} palabras) para la duración objetivo: amplía "
            f"{where}"
        )
    elif -gap > tolerance:
        warnings.append(
            f"Sobran ~{round(-gap)} s (~{round(-gap * wpm / 60)} palabras): recorta o cambia el "
            "formato"
        )


def narration_text(sections: list[dict[str, Any]]) -> str:
    """Texto que se locuta: todas las secciones en orden, sin títulos ni notas visuales."""
    return "\n\n".join(s["text"] for s in sections if s["text"].strip())


def calibrated_wpm(text: str, measured_seconds: float) -> int | None:
    """Palabras por minuto reales de una narración (para estimar mejor el próximo guion)."""
    if measured_seconds <= 0 or words(text) < 20:
        return None
    return round(words(text) * 60 / measured_seconds)


def to_markdown(script: dict[str, Any]) -> str:
    lines = [f"# {script['title']}", ""]
    lines.append(
        f"*{script['format_label']} · tono {script['tone']} · ~{script['estimated_seconds']} s "
        f"(objetivo {script['target_seconds']} s)*"
    )
    for s in script["sections"]:
        label = s["heading"] or s["type"].upper()
        lines += ["", f"## {label} (~{s['seconds_est']} s)", "", s["text"]]
        if s.get("visual_notes"):
            lines += ["", f"> Visual: {s['visual_notes']}"]
    return "\n".join(lines) + "\n"
