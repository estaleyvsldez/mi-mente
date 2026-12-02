"""Intent Analyzer: interpreta instrucciones en lenguaje natural (español).

Funciona con **reglas deterministas** (no hay modelos conectados). Para cada instrucción
identifica: objetivos (una instrucción compuesta se divide en varios), objetivo principal,
información necesaria, módulos y herramientas, restricciones, resultado esperado y acciones
sensibles.

Si la instrucción es ambigua o le falta información para una acción, devuelve una pregunta de
aclaración en lugar de suponer. Si hay un proveedor de modelos con la capacidad ``analysis``, se
le consulta SOLO para instrucciones que las reglas no reconocen, y su respuesta se valida contra la
lista cerrada de intenciones (el modelo no puede inventar acciones nuevas).
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from typing import Any

from stanley.core.models import Capability, Goal, Intent
from stanley.core.reasoning import ModelRequest, ReasoningCoordinator

# --- normalización y entidades --------------------------------------------------------------
VERBS = (
    r"crea|añade|anade|agrega|audita|analiza|revisa|muestra|lista|escanea|busca|genera|"
    r"dame|dime|comprueba|consulta|explica"
)
SPLIT = re.compile(
    r"\s*;\s*|\.\s+(?=\S)|,?\s+(?:y\s+)?(?:luego|despu[eé]s|tambi[eé]n|a continuaci[oó]n)\s+|"
    rf",?\s+y\s+(?=(?:{VERBS})\b)",
    re.IGNORECASE,
)
QUOTED = re.compile(r"[\"“«']([^\"”»']{1,200})[\"”»']")
URL = re.compile(r"https?://[^\s\"'«»<>]+", re.IGNORECASE)
PATH = re.compile(r"(?<![\w/:])(/(?:[\w.\-]+/?)+|[A-Za-z]:\\[^\s\"'«»,;]+)")
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
HOSTNAME = re.compile(r"\b(?:host|servidor|maquina|equipo)\s+([a-z0-9][a-z0-9.\-]*\.[a-z]{2,})\b")
CWE = re.compile(r"\bCWE-\d+\b", re.IGNORECASE)
ATTACK = re.compile(r"\bT\d{4}(?:\.\d{3})?\b")
OWASP = re.compile(r"\bA\d{2}(?::2021)?\b")


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).replace("ñ", "n")


def split_clauses(text: str) -> list[str]:
    return [c.strip(" ,.") for c in SPLIT.split(text) if c and c.strip(" ,.")]


def extract_entities(clause: str) -> dict[str, Any]:
    entities: dict[str, Any] = {}
    quoted = QUOTED.findall(clause)
    if quoted:
        entities["quoted"] = [q.strip() for q in quoted]
    urls = [u.rstrip(".,;)") for u in URL.findall(clause)]
    if urls:
        entities["urls"] = urls
    rest = URL.sub(" ", clause)
    paths = PATH.findall(rest)
    if paths:
        entities["paths"] = paths
    rest = PATH.sub(" ", rest)
    ips = IPV4.findall(rest)
    hosts = ips + HOSTNAME.findall(normalize(rest))
    if hosts:
        entities["hosts"] = hosts
    if "puerto" in normalize(rest):
        numbers = re.findall(r"\b(\d{1,5})\b", IPV4.sub(" ", rest))
        ports = [int(n) for n in numbers if 0 < int(n) < 65536]
        if ports:
            entities["ports"] = ports
    refs = CWE.findall(clause) + ATTACK.findall(clause) + OWASP.findall(clause)
    if refs:
        entities["references"] = [r.upper() for r in refs]
    return entities


def _name_after(keyword: str, clause: str, quoted_index: int = 0) -> str | None:
    """Nombre tras ``keyword`` (entre comillas o hasta el final de la frase, máx. 6 palabras)."""
    quoted = QUOTED.findall(clause)
    if len(quoted) > quoted_index:
        return quoted[quoted_index].strip() or None
    match = re.search(
        rf"{keyword}\s+(?:llamad[oa]\s+|que se llame\s+|de nombre\s+|con nombre\s+)?(.+)$",
        clause,
        re.IGNORECASE,
    )
    if not match:
        return None
    candidate = re.split(
        r"\s+(?:al|en el|para el|del|dentro del)\s+proyecto\b", match[1], flags=re.IGNORECASE
    )[0]
    words = candidate.strip(" .,:;").split()
    if not words or len(words) > 6 or normalize(words[0]) in {"un", "una", "nuevo", "nueva"}:
        return None
    return " ".join(words)


# --- reglas ---------------------------------------------------------------------------------
Rule = tuple[str, Callable[[str], bool]]


def _has(*patterns: str) -> Callable[[str], bool]:
    compiled = [re.compile(p) for p in patterns]
    return lambda text: any(p.search(text) for p in compiled)


SENSITIVE: list[Rule] = [
    (
        "sensitive.destructive",
        _has(r"\b(borra|elimina|destruye|formatea|vacia|delete|remove|wipe|rm -rf)\b"),
    ),
    ("sensitive.publish", _has(r"\b(publica|postea|tuitea|sube (el |un )?video|publish)\b")),
    (
        "sensitive.financial",
        _has(
            r"\b(compra|vende|paga|gasta|transfiere|invierte|"
            r"orden de (compra|venta)|operacion real)\b"
        ),
    ),
    ("sensitive.external", _has(r"\b(envia|manda) (un |una )?(correo|email|mensaje|sms)\b")),
]
DOMAINS: list[tuple[str, str, Callable[[str], bool]]] = [
    (
        "quant.request",
        "quant",
        _has(
            r"\b(trading|backtest|estrategia de inversion|bolsa|"
            r"criptomoneda|acciones de|forex)\b"
        ),
    ),
    ("media.request", "media", _has(r"\b(youtube|tiktok|facebook|guion|miniatura)\b")),
    (
        "dev.request",
        "dev",
        _has(
            r"\b(programa|codigo|codifica|refactoriza|depura|"
            r"escribe (una |un )?(funcion|script|clase))\b",
            # Bloque 13: pedir una aplicación o sistema completo
            r"\b(crea|construye|desarrolla|disena|haz|programa)\w* (una |un |la |el |mi )?"
            r"(aplicacion|app|plataforma|sistema|software|web)\b",
        ),
    ),
    ("brain_lab.request", "brain_lab", _has(r"\b(entrena|fine.?tun|modelo propio)\b")),
]
# MISSION ENGINE (Bloque 10): objetivos complejos que CORE delega en el Mission Engine
MISSIONS: list[Rule] = [
    (
        "mission.create",
        _has(
            r"^(crea|inicia|lanza|empieza|arranca|abre) (una |la )?mision\b",
            r"^mision\s*:",
            r"^encarga a los agentes\b",
        ),
    ),
]
# COMPUTER ENGINE (Bloque 11): acciones en el ordenador. Van DESPUÉS de las sensibles: «borra el
# archivo…» sigue pidiendo aclaración en CORE (se hace desde /ordenador, con autorización).
COMPUTER: list[Rule] = [
    (
        "computer.task",
        _has(
            r"^(en (el|mi) ordenador|ordenador\s*:)",
            r"\b(crea|construye|desarrolla|haz|monta)\w* (una |la )?aplicacion\b.*\binventario\b",
            r"^ejecuta (el comando )?[\"'`«“]",
            r"^crea (una |la )?carpeta\b",
            r"^abre (el |la )?(editor|navegador|explorador|calculadora)\b",
        ),
    ),
]
# STANLEY MEMORY (Bloque 9): se comprueban antes que CYBER («recuerda que los logs…» es memoria)
MEMORY: list[Rule] = [
    (
        "memory.remember",
        _has(
            r"^(recuerda|memoriza|apunta|anota|ten en cuenta)( que| esto| lo siguiente)?\b",
            r"^guarda en (la |tu )?memoria\b",
        ),
    ),
    ("memory.project", _has(r"\b(recuerdas|sabes|hay en (la |tu )?memoria) del proyecto\b")),
    (
        "memory.search",
        _has(
            r"\b(recuerdas|te acuerdas|sabes|hay en (la |tu )?memoria) (de|del|sobre|acerca)\b",
            r"\bbusca en (la |tu )?memoria\b",
        ),
    ),
]
CYBER: list[Rule] = [
    (
        "cyber.ports",
        _has(
            r"\bpuertos?\b.*\b(escanea|comprueba|revisa|analiza|audita|abiertos)|"
            r"\b(escanea|comprueba)\b.*\bpuertos?\b"
        ),
    ),
    ("cyber.web", _has(r"\bcabeceras\b", r"\b(audita|revisa|analiza)\b.*https?://")),
    ("cyber.ssh", _has(r"\bsshd")),
    ("cyber.logs", _has(r"\b(registro|registros|log|logs)\b")),
    ("cyber.permissions", _has(r"\bpermisos\b")),
    (
        "cyber.services",
        _has(
            r"\bservicios expuestos\b",
            r"\bseguridad (de|del) (este |mi )?"
            r"(equipo|ordenador|pc|sistema)\b",
            r"\bpuertos abiertos de este\b",
        ),
    ),
    ("cyber.stanley_config", _has(r"\bconfiguracion de stanley\b")),
    ("cyber.report", _has(r"\b(informe|reporte) de seguridad\b")),
    ("cyber.status", _has(r"\b(estado|postura) de seguridad\b")),
    (
        "knowledge.search",
        _has(
            r"\bcwe-\d+", r"\bque es (la |el )?(owasp|mitre|cwe|cve)", r"\bbase de conocimientos?\b"
        ),
    ),
]
GENERAL: list[Rule] = [
    ("task.create", _has(r"\b(crea|anade|agrega|nueva)\b.*\btarea\b")),
    ("task.list", _has(r"\b(lista|muestra|cuales|ver)\b.*\btareas\b")),
    ("project.create", _has(r"\b(crea|nuevo)\b.*\bproyecto\b")),
    ("project.list", _has(r"\b(lista|muestra|cuales|ver|que)\b.*\bproyectos\b")),
    (
        "system.capabilities",
        _has(
            r"\b(que puedes hacer|capacidades|ayuda|que modulos|"
            r"que sabes hacer)\b"
        ),
    ),
    (
        "system.status",
        _has(
            r"\b(estado|salud)\b.*\b(sistema|stanley|backend)\b",
            r"\b(funciona|estas bien|como estas)\b",
        ),
    ),
]
GOAL_KINDS = frozenset(
    [k for k, _ in SENSITIVE]
    + [k for k, _, _ in DOMAINS]
    + [k for k, _ in MEMORY]
    + [k for k, _ in MISSIONS]
    + [k for k, _ in COMPUTER]
    + [k for k, _ in CYBER]
    + [k for k, _ in GENERAL]
)
SENSITIVE_LABELS = {
    "destructive": "destructiva",
    "publish": "publicación de contenido",
    "financial": "financiera o de gasto",
    "external": "comunicación externa",
}
EXPECTED = {
    "system.status": "Estado real del backend, la base de datos y los módulos",
    "system.capabilities": "Lista de módulos, herramientas y proveedores realmente disponibles",
    "project.create": "Proyecto guardado en la base de datos y verificado",
    "project.list": "Lista de proyectos existentes",
    "task.create": "Tarea guardada en el proyecto indicado y verificada",
    "task.list": "Lista de tareas del proyecto",
    "cyber.report": "Informe de seguridad generado por STANLEY CYBER",
    "cyber.status": "Postura de seguridad actual",
    "knowledge.search": "Entradas de la base de conocimientos de seguridad con su fuente",
    "mission.create": "Misión creada, planificada e iniciada en el Mission Engine",
    "computer.task": "Tarea creada e iniciada en el Computer Engine",
    "dev.request": "Proyecto creado en STANLEY DEV, en espera de aprobar su diseño",
    "quant.request": "Estado real del laboratorio cuantitativo (datos, estrategias, resultados)",
    "media.request": "Estado real del estudio multimedia (proyectos, capacidades y pendientes)",
    "memory.remember": "Recuerdo guardado en STANLEY MEMORY y verificado",
    "memory.search": "Recuerdos relevantes con su origen",
    "memory.project": "Memoria del proyecto: estado, tareas pendientes y recuerdos",
}


def _classify(clause: str) -> tuple[str | None, str | None]:
    """(intención, módulo-dominio) de una frase. Orden: sensible, memoria, CYBER, dominios,
    general."""
    text = normalize(clause)
    groups: list[tuple[list[Rule], str | None]] = [
        (MISSIONS, "mission_engine"),
        (SENSITIVE, None),
        (COMPUTER, "computer"),
        (MEMORY, "memory"),
        (CYBER, "cyber"),
    ]
    for rules, module in groups:
        for kind, matches in rules:
            if matches(text):
                return kind, module
    for kind, domain, matches in DOMAINS:
        if matches(text):
            return kind, domain
    for kind, matches in GENERAL:
        if matches(text):
            return kind, None
    return None, None


_REMEMBER_PREFIX = re.compile(
    r"^\s*(recuerda|memoriza|apunta|anota|ten en cuenta|guarda en (la |tu )?memoria)"
    r"(\s+que|\s+esto|\s+lo siguiente)?[:,]?\s*",
    re.IGNORECASE,
)
_MISSION_PREFIX = re.compile(
    r"^\s*((crea|inicia|lanza|empieza|arranca|abre) (una |la )?misi[oó]n( para| que| de)?|"
    r"misi[oó]n\s*:|encarga a los agentes( que)?)\s*",
    re.IGNORECASE,
)
_ABOUT = re.compile(r"\b(?:de|del|sobre|acerca de)\s+(.+)$", re.IGNORECASE)


def _assistant_entities(kind: str, clause: str, entities: dict[str, Any]) -> dict[str, Any]:
    """Entidades de las intenciones de misiones (Bloque 10) y memoria (Bloque 9)."""
    if kind == "computer.task":
        objective = re.sub(
            r"^(en (el|mi) ordenador|ordenador\s*:)\s*,?", "", clause.strip(), flags=re.I
        )
        entities["objective"] = objective.strip(" ,:") or None
    elif kind == "quant.request":
        entities["question"] = clause.strip(" ,.") if len(clause.strip()) >= 3 else None
    elif kind == "media.request":
        entities["request"] = clause.strip(" ,.") if len(clause.strip()) >= 3 else None
    elif kind == "dev.request":
        entities["idea"] = clause.strip(" ,.") if len(clause.strip()) >= 10 else None
    elif kind == "mission.create":
        goal = _MISSION_PREFIX.sub("", clause, count=1).strip(" :,.")
        entities["goal"] = goal if len(goal.split()) >= 2 else None
    elif kind == "memory.remember":
        content = _REMEMBER_PREFIX.sub("", clause, count=1).strip(" :,.")
        entities["content"] = content if len(content) >= 3 else None
    elif kind == "memory.search":
        match = _ABOUT.search(clause)
        quoted = entities.get("quoted") or []
        query = quoted[0] if quoted else (match[1].strip(" ?¿.") if match else "")
        entities["query"] = query or None
    elif kind == "memory.project":
        entities["project"] = _name_after("proyecto", clause)
    return entities


def _goal_entities(kind: str, clause: str, entities: dict[str, Any]) -> dict[str, Any]:
    if kind == "project.create":
        entities["name"] = _name_after("proyecto", clause)
    elif kind == "task.create":
        entities["title"] = _name_after("tarea", clause)
        match = re.search(r"proyecto\s+[\"“«']([^\"”»']+)[\"”»']", clause, re.IGNORECASE)
        if match:
            entities["project"] = match[1].strip()
    elif kind == "task.list":
        entities["project"] = _name_after("proyecto", clause)
    elif kind == "cyber.logs":
        text = normalize(clause + " " + " ".join(entities.get("paths", [])))
        entities["format"] = (
            "stanley_audit"
            if "audit" in text
            else "web"
            if re.search(r"access|nginx|apache|web", text)
            else "auth"
        )
    elif kind.startswith(("mission.", "memory.", "computer.", "dev.", "quant.", "media.")):
        entities = _assistant_entities(kind, clause, entities)
    elif kind == "knowledge.search":
        refs = entities.get("references")
        entities["query"] = refs[0] if refs else (entities.get("quoted") or [""])[0]
    return entities


TARGET_NEEDS = {
    "cyber.ports": ("hosts", "¿Qué host o IP autorizado quieres comprobar?"),
    "cyber.web": ("urls", "¿Qué URL autorizada quieres revisar?"),
    "cyber.ssh": ("paths", "¿Qué archivo sshd_config autorizado reviso (ruta absoluta)?"),
    "cyber.logs": ("paths", "¿Qué archivo de registro autorizado analizo (ruta absoluta)?"),
    "cyber.permissions": ("paths", "¿Qué carpeta autorizada reviso (ruta absoluta)?"),
}


def _missing(goal: Goal) -> str | None:
    if goal.kind == "project.create" and not goal.entities.get("name"):
        return "¿Cómo se llamará el proyecto? (escríbelo entre comillas)"
    if goal.kind == "task.create" and not goal.entities.get("title"):
        return "¿Cuál es el título de la tarea? (entre comillas)"
    if goal.kind == "task.list" and not goal.entities.get("project"):
        return "¿De qué proyecto quieres ver las tareas?"
    if goal.kind == "mission.create" and not goal.entities.get("goal"):
        return "¿Cuál es el objetivo de la misión?"
    if goal.kind == "memory.remember" and not goal.entities.get("content"):
        return "¿Qué quieres que recuerde?"
    if goal.kind == "memory.search" and not goal.entities.get("query"):
        return "¿Qué quieres que busque en la memoria?"
    if goal.kind == "memory.project" and not goal.entities.get("project"):
        return "¿De qué proyecto? (escríbelo entre comillas)"
    if goal.kind == "knowledge.search" and not goal.entities.get("query"):
        return "¿Qué quieres buscar? (p. ej. CWE-79 o un término entre comillas)"
    need = TARGET_NEEDS.get(goal.kind)
    if need and not goal.entities.get(need[0]):
        return need[1]
    return None


def _clauses(text: str) -> list[str]:
    """Frases de la instrucción. Una tarea del ordenador es UN objetivo aunque lleve «y» («crea
    la aplicación y déjala funcionando»): no se parte (salvo que empiece con una acción sensible).
    """
    if any(matches(normalize(text.strip(" ,."))) for _, matches in COMPUTER) and not any(
        matches(normalize(text)) for _, matches in SENSITIVE
    ):
        return [text.strip(" ,.")]
    return split_clauses(text) or [text]


class IntentAnalyzer:
    def __init__(
        self, reasoning: ReasoningCoordinator, is_available: Callable[[str], bool]
    ) -> None:
        self.reasoning = reasoning
        self.is_available = is_available  # ¿el módulo está registrado de verdad?

    def analyze(self, instruction: str) -> Intent:
        text = instruction.strip()
        goals: list[Goal] = []
        modules: set[str] = set()
        unsupported: list[str] = []
        sensitive: list[str] = []
        unknown: list[str] = []
        source = "rules"
        for clause in _clauses(text):
            kind, module = _classify(clause)
            if kind is None:
                kind, module, source = self._ask_model(clause, source)
            if kind is None:
                unknown.append(clause)
                continue
            if kind.startswith("sensitive."):
                sensitive.append(kind.removeprefix("sensitive."))
                continue
            if module and module != "cyber" and not self.is_available(module):
                unsupported.append(module)
                continue
            if module:
                modules.add(module)
            entities = _goal_entities(kind, clause, extract_entities(clause))
            goals.append(Goal(kind, clause, entities))
        return self._build(text, goals, modules, unsupported, sensitive, unknown, source)

    def _ask_model(self, clause: str, source: str) -> tuple[str | None, str | None, str]:
        response = self.reasoning.request(
            ModelRequest(
                Capability.ANALYSIS,
                prompt=clause,
                system="Clasifica la instrucción en UNA de estas intenciones y responde solo JSON "
                '{"kind": "..."}: ' + ", ".join(sorted(GOAL_KINDS)),
            )
        )
        if response is None:
            return None, None, source
        try:
            kind = json.loads(response.text).get("kind")
        except (ValueError, AttributeError):
            return None, None, source
        if kind not in GOAL_KINDS:  # el modelo no puede inventar intenciones
            return None, None, source
        module = (
            "cyber"
            if str(kind).startswith(("cyber.", "knowledge."))
            else "memory"
            if str(kind).startswith("memory.")
            else "mission_engine"
            if str(kind).startswith("mission.")
            else next((m for k, m, _ in DOMAINS if k == kind), None)
        )
        return kind, module, f"model:{response.provider}"

    def _build(
        self,
        text: str,
        goals: list[Goal],
        modules: set[str],
        unsupported: list[str],
        sensitive: list[str],
        unknown: list[str],
        source: str,
    ) -> Intent:
        clarification = None
        if sensitive:
            clarification = (
                "La instrucción incluye una acción sensible ("
                + ", ".join(SENSITIVE_LABELS[s] for s in sorted(set(sensitive)))
                + "). STANLEY no tiene ninguna herramienta autorizada para hacerla y no la "
                "ejecutará sin una herramienta específica y tu autorización explícita."
            )
        elif not goals and not unsupported:
            clarification = (
                "No he entendido qué quieres conseguir. Puedo: ver el estado del sistema, crear o "
                "listar proyectos y tareas, y usar STANLEY CYBER (auditorías autorizadas, "
                "informes y base de conocimientos). ¿Puedes reformularlo?"
            )
        else:
            clarification = next((q for g in goals if (q := _missing(g))), None)
        if unknown and goals and clarification is None:
            clarification = f"No he entendido esta parte: «{unknown[0]}». ¿Qué quieres que haga?"
        tools = sorted({g.kind for g in goals})
        return Intent(
            instruction=text,
            goals=goals,
            main_objective=goals[0].text if goals else text,
            modules=sorted(modules | ({"core"} if goals else set())),
            tools=tools,
            required_information=[q for g in goals if (q := _missing(g))],
            constraints=["solo objetivos autorizados (STANLEY CYBER)"]
            if "cyber" in modules
            else [],
            expected_result="; ".join(
                EXPECTED.get(g.kind, f"Resultado de {g.kind}") for g in goals
            ),
            sensitive_actions=sorted(set(sensitive)),
            clarification=clarification,
            unsupported=sorted(set(unsupported)),
            source=source,
            confidence=1.0 if source == "rules" else 0.6,
        )
