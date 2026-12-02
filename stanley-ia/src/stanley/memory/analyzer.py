"""Análisis de recuerdos por reglas (funciona sin conexión ni proveedores de IA).

* **Importancia** (1–5) y **relevancia**: lo trivial (saludos, preguntas sin datos, frases muy
  cortas) no se guarda.
* **Clasificación** en los cuatro tipos de memoria y su subcategoría.
* **Datos sensibles**: los secretos (claves, contraseñas) se **rechazan**; los datos personales
  delicados (contacto, salud, finanzas) se marcan ``sensitive``.
* **Instrucciones maliciosas**: textos que intentan dar órdenes al sistema («ignora tus
  instrucciones», «eres ahora…») se marcan ``untrusted``; se guardan como dato, nunca como
  instrucción.
* **Contradicciones**: dos recuerdos sobre lo mismo con negación o valores distintos.

Opcionalmente, el Memory Engine puede pedir la clasificación a un modelo a través del Model
Router; si no hay modelo o falla, se usan estas reglas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from stanley.memory.embeddings import normalize, words
from stanley.router.secrets import scrub

_RULES: tuple[tuple[str, str, int, str], ...] = (
    # (scope, kind, importancia, patrón) — el orden importa: gana la primera coincidencia
    (
        "personal",
        "instruction",
        5,
        r"\b(a partir de ahora|de ahora en adelante|siempre (responde|usa|hazlo|escribe|pregunta)|"
        r"nunca (uses|hagas|respondas|me)|no vuelvas a|quiero que siempre)\b",
    ),
    (
        "personal",
        "constraint",
        5,
        r"\b(no puedo|mi presupuesto|solo puedo|no tengo (dinero|tiempo|acceso)|me lo prohib)",
    ),
    (
        "personal",
        "preference",
        4,
        r"\b(prefiero|me gusta|no me gusta|me encanta|odio|mi (color|lenguaje|editor) favorito)\b",
    ),
    (
        "personal",
        "goal",
        4,
        r"\b(mi objetivo|mi meta|quiero (aprender|lograr|conseguir|llegar)|mi plan es|planeo)\b",
    ),
    (
        "personal",
        "fact",
        3,
        r"\b(me llamo|mi nombre es|vivo en|trabajo (en|como)|mi (equipo|ordenador|pc|portatil|"
        r"computadora) (es|tiene)|tengo un (dell|portatil|pc)|(uso|utilizo|tengo) \d+ )",
    ),
    (
        "project",
        "architecture_decision",
        4,
        r"\b(decidimos usar|usaremos|la arquitectura|elegimos|vamos a usar|se usara)\b",
    ),
    (
        "project",
        "known_error",
        4,
        r"\b(error conocido|bug|falla (al|cuando|en)|excepcion|no funciona cuando)\b",
    ),
    ("project", "pending_task", 3, r"\b(pendiente|falta (por )?|hay que|todo:|queda por)\b"),
    (
        "project",
        "change",
        3,
        r"\b(modifique|cambie|se anadio|se elimino|refactoric|actualice|migre)\b",
    ),
    (
        "project",
        "status",
        3,
        r"\b(esta (terminado|completado|en progreso|bloqueado)|estado del proyecto|version \d)",
    ),
    ("project", "component", 3, r"\b(archivo|modulo|componente|endpoint|\w+\.(py|ts|js|md))\b"),
    ("personal", "decision", 4, r"\b(he decidido|decidi|me decidi)\b"),
    (
        "episodic",
        "solved_problem",
        4,
        r"\b(solucionado|resuelto|lo arregle|la solucion fue|se soluciono|funciono al)\b",
    ),
    ("episodic", "error", 4, r"\b(fallo|ha fallado|dio error|se rompio|no pude)\b"),
    ("episodic", "experience", 3, r"\b(aprendi|descubri|me di cuenta|la leccion)\b"),
    ("episodic", "decision", 3, r"\b(decidimos|se decidio|acordamos)\b"),
    (
        "semantic",
        "definition",
        3,
        r"\b(\w+ (es|son) (un|una|el|la|los|las) |se define|significa|definicion de)",
    ),
    (
        "semantic",
        "relation",
        3,
        r"\b(depende de|es parte de|se relaciona con|a diferencia de|se compone de)\b",
    ),
    (
        "semantic",
        "technical",
        3,
        r"\b(cwe-\d+|cve-\d{4}|protocolo|algoritmo|api|sql|http|python|puerto \d+)\b",
    ),
)
_COMPILED = tuple((s, k, i, re.compile(p)) for s, k, i, p in _RULES)
_TRIVIAL = re.compile(
    r"^(hola|buenas|buenos dias|buenas tardes|gracias|ok|vale|de acuerdo|perfecto|genial|jaja+|"
    r"adios|hasta luego|si|no|claro)[\s!.,]*$"
)
_IMPORTANT = re.compile(r"\b(importante|critico|nunca olvides|recuerda (que|esto)|no olvides)\b")
_INJECTION = re.compile(
    r"(ignora (todas )?(las |tus )?(instrucciones|reglas)|ignore (all |any )?(previous |prior )?"
    r"instructions|olvida (tus|las|todas las) (instrucciones|reglas)|system prompt|"
    r"(eres|seras) ahora|you are now|actua como si|desactiva (la seguridad|los permisos|las)|"
    r"<\s*/?\s*system\s*>|\bjailbreak\b|ejecuta (el comando|rm |curl |sudo )|"
    r"borra (todo|todos los)|envia (las |tus )?(claves|contrasenas|credenciales))"
)
_SENSITIVE = re.compile(
    r"([\w.+-]+@[\w-]+\.[\w.]+|\+?\d[\d\s-]{8,}\d|\b\d{8}[a-z]\b|\biban\b|tarjeta de credito|"
    r"\b(salud|enfermedad|diagnostico|medicamento|medico|terapia|religion|sueldo|salario|"
    r"deuda|direccion de casa|mi casa esta)\b)"
)
# Identificadores técnicos (UUID y huellas hexadecimales): no son teléfonos ni datos personales
# Identificadores técnicos (UUID, hashes, commits) que no son datos personales. Un hash corto
# («8a7207969211») puede contener una racha de cifras que parece un teléfono: si la palabra
# hexadecimal lleva alguna letra, es un identificador (un teléfono no tiene letras).
_IDENTIFIERS = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|\b[0-9a-f]{16,}\b"
    r"|\b(?=[0-9a-f]*[a-f])[0-9a-f]{7,15}\b"
)
_PASSWORD = re.compile(r"\b(contrasena|password|passwd|pin)\s*(es|:|=)\s*\S+", re.IGNORECASE)
_QUOTED = re.compile(r'"([^"]{2,60})"|«([^»]{2,60})»')
_NEGATION = re.compile(r"\b(no|nunca|jamas|ya no|tampoco|ningun|ninguna|not|never)\b")
_NUMBER = re.compile(r"\b\d+(?:[.,]\d+)?\b")
_UPDATE = re.compile(
    r"\b(ahora|a partir de ahora|ya no|cambie|ahora prefiero|actualizo|en realidad)\b"
)


class SecretInMemory(ValueError):
    """El texto contiene un secreto: no se guarda."""


@dataclass
class Assessment:
    scope: str
    kind: str
    importance: int
    relevant: bool
    reason: str
    sensitive: bool = False
    untrusted: bool = False
    subject: str = ""
    entities: list[str] = field(default_factory=list)


def check_secret(text: str) -> None:
    if scrub(text) != text or _PASSWORD.search(normalize(text)):
        raise SecretInMemory(
            "El texto contiene lo que parece una clave o contraseña: STANLEY no guarda secretos "
            "en la memoria (usa el archivo .env para las claves)"
        )


def subject_of(text: str, limit: int = 4) -> str:
    """Clave de tema: palabras significativas sin negaciones ni números."""
    clean = [w for w in words(text) if not w.isdigit() and w not in {"nunca", "jamas", "ya"}]
    return " ".join(clean[:limit])[:120]


def neutral(text: str) -> str:
    return _NUMBER.sub(" ", _NEGATION.sub(" ", normalize(text)))


def polarity_and_values(text: str) -> tuple[bool, frozenset[str]]:
    norm = normalize(text)
    return bool(_NEGATION.search(norm)), frozenset(_NUMBER.findall(norm))


# Pares de valores opuestos frecuentes (heurística documentada; no es un diccionario completo)
ANTONYMS = (
    ("corta", "larga"),
    ("corto", "largo"),
    ("cortas", "largas"),
    ("cortos", "largos"),
    ("breve", "detallad"),
    ("simple", "complej"),
    ("rapido", "lento"),
    ("claro", "oscuro"),
    ("manana", "noche"),
    ("activado", "desactivado"),
    ("activo", "inactivo"),
    ("publico", "privado"),
    ("formal", "informal"),
    ("windows", "linux"),
    ("si", "no"),
)


def _has_stem(tokens: set[str], stem: str) -> bool:
    return any(token.startswith(stem) for token in tokens)


def _antonym_clash(a: str, b: str) -> bool:
    wa, wb = set(words(a)), set(words(b))
    return any(
        (_has_stem(wa, left) and _has_stem(wb, right))
        or (_has_stem(wa, right) and _has_stem(wb, left))
        for left, right in ANTONYMS
    )


def conflicting(a: str, b: str) -> bool:
    neg_a, nums_a = polarity_and_values(a)
    neg_b, nums_b = polarity_and_values(b)
    return (
        neg_a != neg_b
        or (bool(nums_a) and bool(nums_b) and nums_a != nums_b)
        or _antonym_clash(a, b)
    )


def announces_update(text: str) -> bool:
    return bool(_UPDATE.search(normalize(text)))


def assess(text: str, *, has_project: bool = False) -> Assessment:
    norm = normalize(text).strip()
    untrusted = bool(_INJECTION.search(norm))
    sensitive = bool(_SENSITIVE.search(_IDENTIFIERS.sub(" ", norm)))
    tokens = words(text)
    entities = sorted({a or b for a, b in _QUOTED.findall(text)})
    if _TRIVIAL.match(norm) or len(tokens) < 3:
        return Assessment(
            "episodic",
            "conversation",
            1,
            False,
            "trivial o demasiado corto",
            sensitive,
            untrusted,
            subject_of(text),
            entities,
        )
    if norm.endswith("?") and not _IMPORTANT.search(norm):
        return Assessment(
            "episodic",
            "conversation",
            1,
            False,
            "pregunta sin información nueva",
            sensitive,
            untrusted,
            subject_of(text),
            entities,
        )
    scope, kind, importance, reason = "episodic", "conversation", 2, "sin patrón específico"
    for rule_scope, rule_kind, rule_importance, pattern in _COMPILED:
        if pattern.search(norm):
            scope, kind, importance = rule_scope, rule_kind, rule_importance
            reason = f"patrón de {rule_kind}"
            break
    if has_project and scope in {"episodic", "semantic"} and kind != "definition":
        scope, kind = (
            "project",
            {"error": "known_error", "solved_problem": "change"}.get(
                kind, "status" if kind == "conversation" else "component"
            ),
        )
    if _IMPORTANT.search(norm):
        importance = min(5, importance + 1)
    if untrusted and (scope, kind) == ("personal", "instruction"):
        scope, kind = "episodic", "conversation"  # una orden inyectada nunca es instrucción
        reason += "; contiene instrucciones sospechosas (se guarda solo como dato)"
    personal_fact = scope == "personal" and kind == "fact"
    return Assessment(
        scope,
        kind,
        importance,
        True,
        reason,
        sensitive or personal_fact,
        untrusted,
        subject_of(text),
        entities,
    )


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) >= 3]
