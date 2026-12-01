"""Software Architect: de la especificación a un diseño técnico justificado.

* **Selección de tecnologías por criterios**, no siempre la misma:
  - escala esperada;
  - uso sin conexión;
  - número de dependencias;
  - herramientas realmente instaladas (Python, Node);
  - existencia de un generador.

  Si el stack recomendado para la escala no tiene generador todavía, se construye con el mejor
  disponible **y se anota como riesgo y como migración recomendada**.
* Patrones, módulos, esquema de base de datos (tablas, columnas, relaciones, índices), diseño de la
  API (rutas, métodos y roles), riesgos, escalabilidad, diagramas Mermaid y decisiones (ADR).
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from typing import Any

from stanley.dev.spec import EntitySpec, ProductSpec

SQL_TYPES = {
    "text": "TEXT",
    "longtext": "TEXT",
    "integer": "INTEGER",
    "decimal": "REAL",
    "boolean": "INTEGER",
    "date": "TEXT",
    "datetime": "TEXT",
    "email": "TEXT",
    "choice": "TEXT",
    "user": "INTEGER",
    "reference": "INTEGER",
}


@dataclass(frozen=True)
class StackOption:
    id: str
    name: str
    backend: str
    frontend: str
    database: str
    max_scale: str  # personal < small < large
    dependencies: int  # paquetes externos a instalar
    needs: tuple[str, ...]  # herramientas del sistema
    offline: bool
    generator: bool
    notes: str


STACKS: tuple[StackOption, ...] = (
    StackOption(
        "python-stdlib",
        "Python (biblioteca estándar) + SQLite + JavaScript sin frameworks",
        "Python http.server (ThreadingHTTPServer), capas handlers → servicios → repositorio",
        "HTML5 + CSS + JavaScript (módulo SPA sin dependencias)",
        "SQLite (WAL, claves foráneas)",
        "small",
        0,
        ("python",),
        True,
        True,
        "Cero dependencias: se instala en cualquier equipo con Python, también sin Internet",
    ),
    StackOption(
        "fastapi-postgres-react",
        "FastAPI + PostgreSQL + React",
        "FastAPI + SQLAlchemy + Alembic, workers",
        "React + TypeScript + Vite",
        "PostgreSQL (réplicas, índices parciales)",
        "large",
        40,
        ("python", "node", "npm"),
        False,
        False,
        "Escala horizontal, tipado de extremo a extremo; requiere instalar paquetes",
    ),
    StackOption(
        "node-express-postgres",
        "Node.js (Express) + PostgreSQL + Vue",
        "Express + Prisma",
        "Vue 3",
        "PostgreSQL",
        "large",
        30,
        ("node", "npm"),
        False,
        False,
        "Un solo lenguaje en cliente y servidor; requiere instalar paquetes",
    ),
)
SCALE_ORDER = {"personal": 0, "small": 1, "large": 2}


def _available(tool: str) -> bool:
    return tool == "python" or shutil.which(tool) is not None


def select_stack(spec: ProductSpec) -> dict[str, Any]:
    need = SCALE_ORDER[spec.scale]
    evaluated: list[dict[str, Any]] = []
    for option in STACKS:
        missing = [t for t in option.needs if not _available(t)]
        score = 0
        reasons = []
        if SCALE_ORDER[option.max_scale] >= need:
            score += 3
            reasons.append(f"cubre la escala «{spec.scale}»")
        else:
            reasons.append(f"no está pensado para la escala «{spec.scale}»")
        if spec.scale != "large":
            score += 2 if option.dependencies == 0 else 0
            score += 1 if option.offline else 0
        if not missing:
            score += 1
        evaluated.append(
            {
                "id": option.id,
                "name": option.name,
                "score": score,
                "reasons": reasons,
                "missing_tools": missing,
                "generator": option.generator,
                "notes": option.notes,
            }
        )
    ranked = sorted(evaluated, key=lambda o: int(o["score"]), reverse=True)
    buildable = [o for o in ranked if o["generator"] and not o["missing_tools"]]
    chosen = buildable[0] if buildable else None
    recommended = ranked[0]
    return {
        "chosen": chosen["id"] if chosen else None,
        "recommended": recommended["id"],
        "evaluated": ranked,
        "gap": (
            None
            if chosen is None or chosen["id"] == recommended["id"]
            else f"Para la escala «{spec.scale}» se recomienda «{recommended['name']}», pero "
            f"aún no hay generador: se construye con «{chosen['name']}» y se documenta la "
            "migración"
        ),
    }


def table_schema(entity: EntitySpec, spec: ProductSpec) -> dict[str, Any]:
    columns = [{"name": "id", "type": "INTEGER", "constraints": "PRIMARY KEY AUTOINCREMENT"}]
    foreign_keys, indexes = [], []
    tables = {e.name: e.plural for e in spec.entities}
    for f in entity.fields:
        constraints = " ".join(
            c for c in ("NOT NULL" if f.required else "", "UNIQUE" if f.unique else "") if c
        )
        columns.append({"name": f.name, "type": SQL_TYPES[f.type], "constraints": constraints})
        if f.type == "user":
            foreign_keys.append(
                {"column": f.name, "references": "users(id)", "on_delete": "SET NULL"}
            )
            indexes.append(f.name)
        elif f.type == "reference" and f.reference:
            foreign_keys.append(
                {
                    "column": f.name,
                    "references": f"{tables[f.reference]}(id)",
                    "on_delete": "RESTRICT",
                }
            )
            indexes.append(f.name)
    if entity.states:
        columns.append(
            {
                "name": "estado",
                "type": "TEXT",
                "constraints": f"NOT NULL DEFAULT '{entity.initial_state}'",
            }
        )
        indexes.append("estado")
    columns += [
        {"name": "creado", "type": "TEXT", "constraints": "NOT NULL"},
        {"name": "actualizado", "type": "TEXT", "constraints": "NOT NULL"},
    ]
    return {
        "table": entity.plural,
        "columns": columns,
        "foreign_keys": foreign_keys,
        "indexes": [f"ix_{entity.plural}_{c}" for c in indexes],
        "indexed_columns": indexes,
    }


def api_design(spec: ProductSpec) -> list[dict[str, str]]:
    admin = spec.admin_role
    routes = [
        {
            "method": "POST",
            "path": "/api/auth/register",
            "roles": "público",
            "purpose": "Crear cuenta",
        },
        {
            "method": "POST",
            "path": "/api/auth/login",
            "roles": "público",
            "purpose": "Iniciar sesión",
        },
        {
            "method": "POST",
            "path": "/api/auth/logout",
            "roles": "sesión",
            "purpose": "Cerrar sesión",
        },
        {"method": "GET", "path": "/api/me", "roles": "sesión", "purpose": "Usuario actual"},
        {"method": "GET", "path": "/api/users", "roles": admin, "purpose": "Gestionar usuarios"},
        {"method": "PATCH", "path": "/api/users/{id}", "roles": admin, "purpose": "Activar/rol"},
        {
            "method": "GET",
            "path": "/api/stats",
            "roles": "sesión",
            "purpose": "Panel y estadísticas",
        },
        {"method": "GET", "path": "/api/health", "roles": "público", "purpose": "Estado"},
    ]
    for e in spec.entities:
        base = f"/api/{e.plural}"
        seen = ", ".join(sorted(e.visibility))
        routes += [
            {"method": "GET", "path": base, "roles": seen, "purpose": f"Listar {e.label_plural}"},
            {
                "method": "POST",
                "path": base,
                "roles": ", ".join(e.create_roles),
                "purpose": f"Crear {e.label}",
            },
            {"method": "GET", "path": f"{base}/{{id}}", "roles": seen, "purpose": "Detalle"},
        ]
        if e.edit_roles:
            routes.append(
                {
                    "method": "PATCH",
                    "path": f"{base}/{{id}}",
                    "roles": ", ".join(e.edit_roles),
                    "purpose": "Modificar",
                }
            )
        if e.delete_roles:
            routes.append(
                {
                    "method": "DELETE",
                    "path": f"{base}/{{id}}",
                    "roles": ", ".join(e.delete_roles),
                    "purpose": "Eliminar",
                }
            )
        for t in e.transitions:
            routes.append(
                {
                    "method": "POST",
                    "path": f"{base}/{{id}}/{t.name}",
                    "roles": ", ".join(t.roles),
                    "purpose": f"{t.label}: {' / '.join(t.from_states)} → {t.to_state}",
                }
            )
    return routes


def _diagrams(spec: ProductSpec, schemas: list[dict[str, Any]]) -> dict[str, str]:
    components = [
        "flowchart LR",
        "  UI[Navegador: SPA HTML/CSS/JS] -->|JSON + token| API[Servidor HTTP: rutas]",
        "  API --> AUTH[Autenticación y roles]",
        "  API --> SVC[Servicios: validación, flujos, cálculos]",
        "  SVC --> REPO[Repositorio SQL parametrizado]",
        "  REPO --> DB[(SQLite)]",
        "  SVC --> JOBS[Tareas en segundo plano: limpieza de sesiones]",
    ]
    er = ["erDiagram", "  users {", "    int id", "    text email", "    text rol", "  }"]
    for schema in schemas:
        er.append(f"  {schema['table']} {{")
        er += [f"    {c['type'].lower()} {c['name']}" for c in schema["columns"][:8]]
        er.append("  }")
        for fk in schema["foreign_keys"]:
            target = fk["references"].split("(")[0]
            er.append(f"  {target} ||--o{{ {schema['table']} : {fk['column']}")
    return {"components": "\n".join(components), "er": "\n".join(er)}


@dataclass
class ArchitectureDesign:
    stack: dict[str, Any]
    modules: list[dict[str, str]]
    patterns: list[dict[str, str]]
    database: list[dict[str, Any]]
    api: list[dict[str, str]]
    risks: list[dict[str, str]]
    scalability: list[str]
    security: list[str]
    decisions: list[dict[str, str]]
    diagrams: dict[str, str]
    dependencies: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def design(spec: ProductSpec) -> ArchitectureDesign:
    stack = select_stack(spec)
    schemas = [table_schema(e, spec) for e in spec.entities]
    modules = [
        {"name": "auth", "responsibility": "Registro, inicio de sesión, sesiones con caducidad"},
        {"name": "usuarios", "responsibility": "Usuarios, roles y activación (administración)"},
        *[
            {
                "name": e.plural,
                "responsibility": f"CRUD, validación y permisos de {e.label_plural}"
                + (" + flujo de estados" if e.states else ""),
            }
            for e in spec.entities
        ],
        {"name": "panel", "responsibility": "Estadísticas y panel administrativo"},
        {"name": "frontend", "responsibility": "SPA: navegación por rol, formularios, tablas"},
        {"name": "db", "responsibility": "Esquema, migraciones versionadas, transacciones"},
    ]
    patterns = [
        {
            "pattern": "Arquitectura en capas",
            "why": "Rutas, lógica y datos separados: probables por separado",
        },
        {
            "pattern": "Repositorio con SQL parametrizado",
            "why": "Evita la inyección SQL y centraliza el acceso",
        },
        {
            "pattern": "Control de acceso basado en roles (RBAC)",
            "why": f"{len(spec.roles)} roles con permisos distintos",
        },
    ]
    if any(e.states for e in spec.entities):
        patterns.append(
            {
                "pattern": "Máquina de estados",
                "why": "Transiciones válidas explícitas y comprobadas en el servidor",
            }
        )
    if any(e.computed for e in spec.entities):
        patterns.append(
            {
                "pattern": "Campos calculados en el servidor",
                "why": "Una sola fuente de verdad para los resultados",
            }
        )
    risks = [
        {
            "risk": f"Funcionalidad pendiente: {p}",
            "mitigation": "Se documenta; requiere servicio externo y decisión de la persona",
        }
        for p in spec.pending_features
    ]
    if stack["gap"]:
        risks.append(
            {"risk": stack["gap"], "mitigation": "Capas separadas para migrar BD y servidor"}
        )
    risks.append(
        {
            "risk": "SQLite admite un solo escritor a la vez",
            "mitigation": "WAL y transacciones cortas; PostgreSQL si crece la concurrencia",
        }
    )
    scalability = [
        f"Escala declarada: {spec.scale}. Servidor de hilos: decenas de usuarios simultáneos.",
        "Índices en claves foráneas y estado para listados filtrados.",
        "Para miles de usuarios: PostgreSQL, varios procesos tras un proxy y caché de sesiones.",
    ]
    security = [
        "Contraseñas con PBKDF2-SHA256 (600 000 iteraciones) y sal; nunca en texto plano",
        "Tokens de sesión aleatorios con caducidad; solo se guarda su hash",
        "Permisos comprobados en el servidor en cada ruta (no solo en la interfaz)",
        "SQL siempre parametrizado; validación de tipos y longitudes",
        "Interfaz sin innerHTML (textContent) y cabeceras de seguridad",
    ]
    decisions = [
        {
            "title": f"Stack: {stack['chosen']}",
            "context": f"Escala {spec.scale}, {len(spec.entities)} entidades",
            "decision": f"Se construye con {stack['chosen']}",
            "alternatives": ", ".join(
                o["id"] for o in stack["evaluated"] if o["id"] != stack["chosen"]
            ),
            "consequences": stack["gap"] or "Sin dependencias externas; despliegue local inmediato",
        },
        {
            "title": "Autenticación propia con tokens",
            "context": "Varios roles",
            "decision": "Tokens opacos en cabecera Authorization",
            "alternatives": "Cookies + CSRF, JWT",
            "consequences": "Sin CSRF; revocación inmediata al cerrar sesión",
        },
    ]
    return ArchitectureDesign(
        stack=stack,
        modules=modules,
        patterns=patterns,
        database=schemas,
        api=api_design(spec),
        risks=risks,
        scalability=scalability,
        security=security,
        decisions=decisions,
        diagrams=_diagrams(spec, schemas),
        dependencies=[],
    )


def to_markdown(spec: ProductSpec, d: ArchitectureDesign) -> str:
    lines = [f"# Arquitectura · {spec.name}", "", spec.summary, "", "## Stack", ""]
    for o in d.stack["evaluated"]:
        mark = "✔" if o["id"] == d.stack["chosen"] else " "
        lines.append(
            f"- [{mark}] **{o['name']}** (puntuación {o['score']}; generador: "
            f"{'sí' if o['generator'] else 'pendiente'}): {'; '.join(o['reasons'])}"
        )
    if d.stack["gap"]:
        lines += ["", f"> {d.stack['gap']}"]
    lines += ["", "## Módulos", ""] + [
        f"- **{m['name']}**: {m['responsibility']}" for m in d.modules
    ]
    lines += ["", "## Patrones", ""] + [f"- **{p['pattern']}**: {p['why']}" for p in d.patterns]
    lines += ["", "## Base de datos", ""]
    for t in d.database:
        cols = ", ".join(
            f"{c['name']} {c['type']} {c['constraints']}".strip() for c in t["columns"]
        )
        lines.append(f"- `{t['table']}`: {cols}; índices: {', '.join(t['indexes']) or '—'}")
    lines += ["", "## API", "", "| Método | Ruta | Roles | Para qué |", "|---|---|---|---|"]
    lines += [f"| {r['method']} | `{r['path']}` | {r['roles']} | {r['purpose']} |" for r in d.api]
    lines += ["", "## Riesgos", ""] + [f"- {r['risk']} → {r['mitigation']}" for r in d.risks]
    lines += ["", "## Escalabilidad", ""] + [f"- {s}" for s in d.scalability]
    lines += ["", "## Seguridad", ""] + [f"- {s}" for s in d.security]
    lines += ["", "## Decisiones (ADR)", ""]
    for adr in d.decisions:
        lines += [
            f"### {adr['title']}",
            f"- Contexto: {adr['context']}",
            f"- Decisión: {adr['decision']}",
            f"- Alternativas: {adr['alternatives']}",
            f"- Consecuencias: {adr['consequences']}",
            "",
        ]
    lines += [
        "## Diagramas",
        "",
        "```mermaid",
        d.diagrams["components"],
        "```",
        "",
        "```mermaid",
        d.diagrams["er"],
        "```",
        "",
    ]
    return "\n".join(lines)
