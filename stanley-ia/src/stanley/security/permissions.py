"""Permission System y Authorization Manager: niveles READ, WRITE, EXECUTE y ADMIN por módulo.

Los niveles son **acumulativos**: ADMIN incluye EXECUTE, que incluye WRITE, que incluye READ.

* READ: consultar.
* WRITE: crear o modificar datos (proyectos, recuerdos, misiones en borrador…).
* EXECUTE: ejecutar acciones (misiones, herramientas, comandos del ordenador) y aprobarlas.
* ADMIN: usuarios, permisos, configuración y seguridad.

Cada rol tiene niveles por defecto; el propietario puede conceder o retirar un nivel concreto a un
usuario en un módulo (``user_permissions``), que sustituye al de su rol **en ese módulo**.

El mapa de rutas (:func:`route_permission`) asigna a **cada** endpoint de la API su módulo y el
nivel necesario. Una ruta de la API que no esté en el mapa exige ADMIN (cerrado por defecto).
"""

from __future__ import annotations

import re
from enum import IntEnum


class Level(IntEnum):
    NONE = 0
    READ = 1
    WRITE = 2
    EXECUTE = 3
    ADMIN = 4

    @classmethod
    def parse(cls, raw: str) -> Level:
        try:
            return cls[raw.strip().upper()]
        except KeyError as exc:
            raise ValueError(f"Nivel desconocido: {raw}") from exc


MODULES = (
    "system",
    "users",
    "projects",
    "runs",
    "configuration",
    "cyber",
    "core",
    "model_router",
    "memory",
    "missions",
    "computer",
    "security",
    "dev",
    "quant",
    "media",
)
_ADMIN_ONLY = {"users", "configuration", "security"}
ROLE_DEFAULTS: dict[str, dict[str, Level]] = {
    "owner": dict.fromkeys(MODULES, Level.ADMIN),
    "member": {m: (Level.READ if m in _ADMIN_ONLY else Level.EXECUTE) for m in MODULES},
    "viewer": {m: (Level.NONE if m == "security" else Level.READ) for m in MODULES},
    # Cuentas de servicio (procesos de IA): leen y escriben, nunca ejecutan ni administran
    "service": {m: (Level.NONE if m in _ADMIN_ONLY else Level.WRITE) for m in MODULES},
}

# (método o "*", expresión de la ruta tras /api/v1, módulo, nivel). Gana la PRIMERA coincidencia.
_RULES: list[tuple[str, str, str, Level]] = [
    ("GET", r"/health", "system", Level.READ),
    # Rutas de la propia sesión (quién soy, cerrar sesión, cambiar MI contraseña): cualquier
    # usuario autenticado. Todos los roles tienen READ en «system».
    ("*", r"/auth/(me|logout|password)", "system", Level.READ),
    ("*", r"/auth/(status|login|bootstrap)", "system", Level.READ),  # públicas (sin sesión)
    (
        "GET",
        r"/(system|modules|capabilities|stats|activity|events|version|status)(/.*)?",
        "system",
        Level.READ,
    ),
    ("GET", r"/model-configs(/.*)?", "configuration", Level.READ),
    ("*", r"/model-configs(/.*)?", "configuration", Level.ADMIN),
    ("GET", r"/users(/.*)?", "users", Level.READ),
    ("*", r"/users(/.*)?", "users", Level.ADMIN),
    ("GET", r"/projects(/.*)?", "projects", Level.READ),
    ("*", r"/projects(/.*)?", "projects", Level.WRITE),
    ("GET", r"/tasks(/.*)?", "projects", Level.READ),
    ("*", r"/tasks(/.*)?", "projects", Level.WRITE),
    ("GET", r"/runs(/.*)?", "runs", Level.READ),
    ("*", r"/runs(/.*)?", "runs", Level.EXECUTE),
    ("GET", r"/(config|settings|configuration)(/.*)?", "configuration", Level.READ),
    ("*", r"/(config|settings|configuration)(/.*)?", "configuration", Level.ADMIN),
    ("GET", r"/cyber(/.*)?", "cyber", Level.READ),
    ("*", r"/cyber/(checks|confirmations|run)(/.*)?", "cyber", Level.EXECUTE),
    ("*", r"/cyber(/.*)?", "cyber", Level.WRITE),
    ("GET", r"/core(/.*)?", "core", Level.READ),
    ("*", r"/core/missions/[^/]+/(run|approve|steps/.*)", "core", Level.EXECUTE),
    ("*", r"/core(/.*)?", "core", Level.WRITE),
    ("GET", r"/router(/.*)?", "model_router", Level.READ),
    ("*", r"/router/(budget|providers|models|config)(/.*)?", "model_router", Level.ADMIN),
    ("*", r"/router(/.*)?", "model_router", Level.EXECUTE),
    ("GET", r"/memory(/.*)?", "memory", Level.READ),
    ("POST", r"/memory/(search|context|query)(/.*)?", "memory", Level.READ),
    ("*", r"/memory(/.*)?", "memory", Level.WRITE),
    ("GET", r"/missions(/.*)?", "missions", Level.READ),
    ("GET", r"/agents(/.*)?", "missions", Level.READ),
    ("POST", r"/missions/plan", "missions", Level.READ),
    (
        "*",
        r"/missions/(approvals/.*|[^/]+/(start|resume|pause|cancel)|[^/]+/tasks/.*)",
        "missions",
        Level.EXECUTE,
    ),
    ("*", r"/agents(/.*)?", "missions", Level.ADMIN),
    ("*", r"/missions(/.*)?", "missions", Level.WRITE),
    ("GET", r"/computer(/.*)?", "computer", Level.READ),
    ("POST", r"/computer/(plan|commands/check)", "computer", Level.READ),
    ("*", r"/computer(/.*)?", "computer", Level.EXECUTE),
    ("GET", r"/dev(/.*)?", "dev", Level.READ),
    # Registrar un proyecto existente, editar archivos o responder preguntas: WRITE. Crear un
    # proyecto (lo pone en marcha), aprobar el diseño o una sobrescritura y ejecutar: EXECUTE.
    ("*", r"/dev/projects/import", "dev", Level.WRITE),
    ("*", r"/dev/projects/[^/]+/(file|answers)", "dev", Level.WRITE),
    ("*", r"/dev(/.*)?", "dev", Level.EXECUTE),
    # STANLEY QUANT: consultar y calcular (análisis, tamaño, comparar, interpretar) es READ;
    # backtests, estudios, órdenes simuladas y evaluar alertas, EXECUTE; límites de riesgo, ADMIN.
    ("GET", r"/quant(/.*)?", "quant", Level.READ),
    (
        "POST",
        r"/quant/(analysis/[a-z]+|risk/size|runs/compare|runs/[^/]+/interpret)",
        "quant",
        Level.READ,
    ),
    ("PUT", r"/quant/risk/limits", "quant", Level.ADMIN),
    (
        "POST",
        r"/quant/(backtests|walkforward|research|orders|alerts/evaluate)",
        "quant",
        Level.EXECUTE,
    ),
    ("*", r"/quant(/.*)?", "quant", Level.WRITE),
    # STANLEY MEDIA: consultar y analizar sin guardar es READ; procesar con ffmpeg, narrar,
    # renderizar, componer, reutilizar y publicar, EXECUTE; ocultar originales, ADMIN.
    ("GET", r"/media(/.*)?", "media", Level.READ),
    (
        "POST",
        r"/media/(contents/[^/]+/seo|projects/[^/]+/(audience|translation/check))",
        "media",
        Level.READ,
    ),
    ("POST", r"/media/assets/[^/]+/hide", "media", Level.ADMIN),
    (
        "POST",
        r"/media/(assets/[^/]+/(process|silences)|scripts/[^/]+/narrate|timelines/[^/]+/render"
        r"|contents/[^/]+/(thumbnails|repurpose|carousel|subtitles/from-narration)"
        r"|posts/[^/]+/publish)",
        "media",
        Level.EXECUTE,
    ),
    ("*", r"/media(/.*)?", "media", Level.WRITE),
    ("GET", r"/security/status", "security", Level.READ),
    ("POST", r"/security/scan", "security", Level.READ),
    ("*", r"/security(/.*)?", "security", Level.ADMIN),
]
_COMPILED = [(m, re.compile(p + r"/?"), mod, lvl) for m, p, mod, lvl in _RULES]


def route_permission(method: str, path: str) -> tuple[str, Level]:
    """Módulo y nivel necesarios para ``method path`` (ruta sin el prefijo ``/api/v1``)."""
    for rule_method, pattern, module, level in _COMPILED:
        if rule_method in {"*", method} and pattern.fullmatch(path):
            return module, level
    return "security", Level.ADMIN  # ruta desconocida: cerrada por defecto


def effective_levels(role: str, overrides: dict[str, str] | None = None) -> dict[str, Level]:
    levels = dict(ROLE_DEFAULTS.get(role, ROLE_DEFAULTS["viewer"]))
    for module, raw in (overrides or {}).items():
        if module in levels:
            levels[module] = Level.parse(raw)
    return levels


def allowed(levels: dict[str, Level], module: str, needed: Level) -> bool:
    return levels.get(module, Level.NONE) >= needed
