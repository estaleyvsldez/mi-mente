"""Requirements Analyzer: de una idea en lenguaje natural a una :class:`ProductSpec`.

1. **Con modelo** (si el Model Router tiene uno utilizable): se le pide la especificación en JSON
   y se **valida** con :class:`ProductSpec`; si no es válida, se usa el camino por reglas y se
   anota por qué.
2. **Por reglas** (siempre disponible): arquetipos de :mod:`stanley.dev.knowledge` + extracción de
   entidades del texto. Lo que falta se convierte en **preguntas** con su valor por defecto
   explícito (supuesto) o, si no se puede construir con responsabilidad, en preguntas
   **bloqueantes**.

Las respuestas a «campos_<entidad>» se interpretan sin modelo: ``nombre, precio (decimal),
fecha (fecha)``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from stanley.dev.knowledge import ARCHETYPES, Archetype, F, _role
from stanley.dev.spec import EntitySpec, FieldSpec, ProductSpec, Question, slugify

ModelAsk = Callable[[str, str], str | None]  # (sistema, prompt) → texto o None si no hay modelo

TYPE_WORDS = {
    "texto": "text",
    "text": "text",
    "texto largo": "longtext",
    "largo": "longtext",
    "numero": "integer",
    "entero": "integer",
    "cantidad": "integer",
    "decimal": "decimal",
    "dinero": "decimal",
    "importe": "decimal",
    "precio": "decimal",
    "fecha": "date",
    "fecha y hora": "datetime",
    "hora": "datetime",
    "si/no": "boolean",
    "booleano": "boolean",
    "correo": "email",
    "email": "email",
}
PENDING_HINTS = {
    r"\b(pago|pagos|pagar|cobro|cobrar|tarjeta|stripe|paypal)\b": (
        "cobro real con una pasarela de pagos"
    ),
    r"\b(mapa|mapas|gps|ubicacion|geolocaliz)\w*": "mapas y ubicación GPS",
    r"\b(notificacion|notificaciones|push|sms)\w*": "notificaciones push o SMS",
    r"\b(correo|correos|email|emails)\b": "envío de correos",
    r"\b(inteligencia artificial|machine learning|modelo de ia)\b": "funciones de IA",
    r"\b(app movil|aplicacion movil|android|ios|iphone)\b": "aplicación móvil nativa",
}
_ENTITY_VERBS = re.compile(
    r"\b(?:gestionar|registrar|administrar|controlar|llevar(?: el)? control de|guardar|"
    r"organizar|crear|publicar|seguir)\s+(?:mis |mis propias |los |las |el |la |sus )?"
    r"([a-zñ]+(?:\s+(?:y|e)\s+[a-zñ]+)?)",
)
_STOP = {"datos", "informacion", "cosas", "todo", "aplicacion", "app", "sistema", "usuarios"}
SPEC_SYSTEM = (
    "Eres un analista de software. Devuelve SOLO un JSON válido con la especificación de producto "
    "según este esquema JSON. No inventes integraciones externas: lo que requiera servicios de "
    "terceros va en pending_features y en questions. Exactamente un rol con admin=true."
)


def normalize(text: str) -> str:
    return slugify(text, " ")


def _score(archetype: Archetype, words: set[str]) -> int:
    return sum(1 for k in archetype.keywords if k in words)


def choose_archetype(text: str) -> Archetype | None:
    words = set(normalize(text).split())
    ranked = sorted(ARCHETYPES.values(), key=lambda a: _score(a, words), reverse=True)
    return ranked[0] if ranked and _score(ranked[0], words) > 0 else None


def _name(idea: str, fallback: str) -> str:
    match = re.search(
        r"\b(?:aplicaci[oó]n|app|sistema|plataforma|web)\s+(?:para|de)\s+([^,.;]{3,60})",
        idea,
        re.IGNORECASE,
    )
    name = match.group(1).strip() if match else fallback
    name = re.split(r"\s+(?:donde|que|en la que|con)\s+", name)[0]
    name = (
        re.sub(
            r"^(?:gestionar|registrar|administrar|controlar|llevar|organizar|guardar)\s+"
            r"(?:el control de\s+)?(?:mis|los|las|el|la|sus)?\s*",
            "",
            name,
            flags=re.IGNORECASE,
        )
        or name
    )
    return name[:1].upper() + name[1:]


def _scale(text: str) -> str:
    if re.search(r"\b(miles|millones|escalable|masivo|nacional|muchos usuarios)\b", text):
        return "large"
    if re.search(r"\b(mis|mi|personal|para mi|yo)\b", text):
        return "personal"
    return "small"


def _plural_to_singular(word: str) -> str:
    if word.endswith("ones"):
        return word[:-4] + "on"
    if word.endswith("es") and not word.endswith(("tes", "des", "jes")) and len(word) > 4:
        return word[:-2]
    return word[:-1] if word.endswith("s") else word


def _generic_entities(text: str) -> list[str]:
    found: list[str] = []
    for match in _ENTITY_VERBS.finditer(text):
        for word in re.split(r"\s+(?:y|e)\s+", match.group(1)):
            word = word.strip()
            if len(word) > 3 and word not in _STOP and word not in found:
                found.append(word)
    return found[:6]


def _generic_entity(plural_word: str) -> EntitySpec:
    plural = slugify(plural_word)
    singular = slugify(_plural_to_singular(plural_word))
    if singular == plural:
        plural = f"{plural}s"
    label = plural_word.capitalize()
    return EntitySpec(
        name=singular,
        plural=plural,
        label=_plural_to_singular(plural_word).capitalize(),
        label_plural=label,
        fields=[
            F("nombre", "Nombre", required=True),
            F("descripcion", "Descripción", "longtext"),
            F("fecha", "Fecha", "date"),
            F("autor", "Creado por", "user", auto="current_user"),
        ],
        owner_field="autor",
        create_roles=["usuario", "admin"],
        edit_roles=["usuario", "admin"],
        delete_roles=["usuario", "admin"],
        visibility={"usuario": "own", "admin": "all"},
    )


def parse_fields(answer: str) -> list[FieldSpec]:
    """«nombre, precio (decimal), fecha (fecha)» → campos (sin modelo)."""
    fields: list[FieldSpec] = []
    for part in [p.strip() for p in re.split(r"[,;\n]", answer) if p.strip()][:30]:
        match = re.fullmatch(r"(.+?)\s*(?:\((.+)\))?\s*(\*)?", part)
        if not match:
            continue
        label, type_word, star = match.group(1).strip(), match.group(2), match.group(3)
        name = slugify(label)
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", name) or name in {"id", "estado"}:
            continue
        kind = TYPE_WORDS.get(normalize(type_word or ""), "text")
        if any(f.name == name for f in fields):
            continue
        fields.append(
            FieldSpec(
                name=name,
                label=label[:80],
                type=kind,  # type: ignore[arg-type]
                required=bool(star),
            )
        )
    return fields


def _apply_answers(spec: dict[str, Any], answers: dict[str, str]) -> None:
    for entity in spec["entities"]:
        answer = answers.get(f"campos_{entity['name']}")
        if not answer:
            continue
        parsed = parse_fields(answer)
        if parsed:
            keep = [f for f in entity["fields"] if f.get("auto")]
            entity["fields"] = [f.model_dump() for f in parsed] + keep
            spec["assumptions"].append(f"Campos de {entity['label']} indicados por la persona")


def _from_archetype(archetype: Archetype, text: str, pending: list[str]) -> dict[str, Any]:
    roles = archetype.roles()
    for word, (role, label) in archetype.synonyms.items():
        if re.search(rf"\b{word}\b", text):
            for r in roles:
                if r.name == role:
                    r.label = label
    return {
        "roles": roles,
        "entities": archetype.entities(),
        "features": list(archetype.features),
        "pending": sorted(set(pending) | set(archetype.pending)),
        "questions": list(archetype.questions),
        "assumptions": [f"Se interpreta como «{archetype.title}»", *archetype.assumptions],
    }


def _generic(text: str, answers: dict[str, str], pending: list[str]) -> dict[str, Any]:
    nouns = _generic_entities(text)
    if not nouns and answers.get("entidades"):
        # Se separa ANTES de normalizar: normalize() elimina la puntuación (las comas)
        nouns = [
            normalize(n).strip()
            for n in re.split(r"[,;\n]|\s+y\s+|\s+e\s+", answers["entidades"])
            if len(normalize(n).strip()) > 3
        ][:6]
    entities = [_generic_entity(n) for n in nouns]
    questions = [
        Question(
            id=f"campos_{e.name}",
            text=f"¿Qué datos guardas de cada {e.label.lower()}? Formato: «nombre, precio "
            "(decimal), fecha (fecha)»; un * marca los obligatorios",
            default="nombre, descripción y fecha",
        )
        for e in entities
    ]
    if not entities:
        questions.insert(
            0,
            Question(
                id="entidades",
                blocking=True,
                text="¿Qué información debe gestionar la aplicación? (por ejemplo: «clientes, "
                "facturas y pagos»)",
            ),
        )
    return {
        "roles": [_role("usuario", "Usuario"), _role("admin", "Administrador", admin=True)],
        "entities": entities,
        "features": ["autenticación", "registros por usuario", "panel administrativo"],
        "pending": pending,
        "questions": questions,
        "assumptions": ["Dominio no reconocido: estructura genérica que conviene revisar"],
    }


def analyze_rules(idea: str, answers: dict[str, str] | None = None) -> ProductSpec:
    answers = dict(answers or {})
    text = normalize(idea)
    archetype = choose_archetype(idea)
    pending = [p for pattern, p in PENDING_HINTS.items() if re.search(pattern, text)]
    parts = (
        _from_archetype(archetype, text, pending)
        if archetype is not None
        else _generic(text, answers, pending)
    )
    features = parts["features"]
    if re.search(r"\b(panel|administrador|administrativo|admin)\b", text):
        features.append("panel administrativo")
    name = _name(idea, archetype.title if archetype else "Aplicación")[:80]
    slug = slugify(name, "-")[:40].strip("-")
    data: dict[str, Any] = {
        "name": name,
        "slug": slug if re.fullmatch(r"[a-z][a-z0-9-]{1,39}", slug) else "aplicacion",
        "summary": idea.strip()[:2000],
        "original_idea": idea.strip()[:10_000],
        "archetype": archetype.id if archetype else "generic",
        "roles": [r.model_dump() for r in parts["roles"]],
        "entities": [e.model_dump() for e in parts["entities"]],
        "features": sorted(set(features)),
        "pending_features": parts["pending"],
        "scale": _scale(text),
        "assumptions": parts["assumptions"],
        "questions": [q.model_dump() for q in parts["questions"]],
        "answers": answers,
        "source": "rules",
    }
    _apply_answers(data, answers)
    for question in parts["questions"]:
        if question.id not in answers and question.default and not question.blocking:
            data["assumptions"].append(f"{question.text} → {question.default}")
    return ProductSpec.model_validate(data)


def analyze(
    idea: str, answers: dict[str, str] | None = None, *, ask_model: ModelAsk | None = None
) -> tuple[ProductSpec, list[str]]:
    """Especificación y notas (qué camino se usó y por qué)."""
    notes: list[str] = []
    if ask_model is not None:
        schema = json.dumps(ProductSpec.model_json_schema(), ensure_ascii=False)[:15_000]
        prompt = f"Esquema:\n{schema}\n\nIdea:\n{idea}\n\nRespuestas previas: {answers or {}}"
        raw = ask_model(SPEC_SYSTEM, prompt)
        if raw is None:
            notes.append("Sin modelo utilizable en el Model Router: análisis por reglas")
        else:
            try:
                body = raw[raw.index("{") : raw.rindex("}") + 1]
                spec = ProductSpec.model_validate(
                    {**json.loads(body), "source": "model", "original_idea": idea[:10_000]}
                )
                notes.append("Especificación propuesta por un modelo y validada")
                return spec, notes
            except (ValueError, ValidationError) as exc:
                notes.append(
                    f"La respuesta del modelo no era una especificación válida: "
                    f"{str(exc)[:200]}; se usa el análisis por reglas"
                )
    else:
        notes.append("Análisis por reglas (arquetipos y extracción de entidades)")
    return analyze_rules(idea, answers), notes
