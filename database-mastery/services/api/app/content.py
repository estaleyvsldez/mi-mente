"""Game content: datasets, competencies, map, lesson 1 and mission 1.

Correct answers and reference solutions live only here (server side). The API never sends them to the client.
"""

from __future__ import annotations

import random
from decimal import Decimal

DATASET_VERSION = "v2"  # v2: clientes.telefono (with NULLs) for the NULL lesson
HIDDEN_SEEDS = (2, 3)
VISIBLE_SEED = 1

# ---------------------------------------------------------------- datasets ---
NOMBRES = ["Lucía", "Hugo", "Martina", "Mateo", "Sofía", "Leo", "Valeria", "Daniel", "Paula", "Álvaro", "Julia", "Pablo",
           "Carla", "Manuel", "Elena", "Adrián", "Irene", "Diego", "Noa", "Javier", "Alba", "Mario", "Sara", "Marcos"]
APELLIDOS = ["García", "Martín", "López", "Sánchez", "Pérez", "Gómez", "Ruiz", "Díaz", "Moreno", "Álvarez", "Romero",
             "Navarro", "Torres", "Domínguez", "Vázquez", "Ramos", "Gil", "Serrano", "Molina", "Castro"]
CIUDADES = ["Madrid", "Barcelona", "Valencia", "Sevilla", "Bilbao", "Málaga"]
PRODUCTOS = [("Auriculares Pulse", "electrónica", 59.90), ("Teclado Nova", "electrónica", 89.00), ("Lámpara Halo", "hogar", 34.50),
             ("Mochila Orbit", "accesorios", 45.00), ("Cafetera Brew", "hogar", 129.00), ("Reloj Vector", "accesorios", 149.90),
             ("Altavoz Echo", "electrónica", 75.00), ("Botella Flux", "deporte", 19.90), ("Esterilla Core", "deporte", 29.00),
             ("Monitor Prism 27", "electrónica", 249.00), ("Silla Axis", "hogar", 189.00), ("Zapatillas Drift", "deporte", 99.90)]


def _slug(s: str) -> str:
    table = str.maketrans("áéíóúÁÉÍÓÚñÑ", "aeiouAEIOUnN")
    return s.translate(table).lower().replace(" ", ".")


def retail_rows(seed: int) -> dict[str, list[tuple]]:
    """Synthetic Global Retail data. Deterministic per seed; every city has customers above and below each threshold."""
    r = random.Random(seed * 7919)
    clientes, used = [], set()
    n = 42 + r.randint(0, 10)
    for i in range(1, n + 1):
        while True:
            nombre = f"{r.choice(NOMBRES)} {r.choice(APELLIDOS)}"
            if nombre not in used:
                used.add(nombre)
                break
        ciudad = CIUDADES[(i - 1) % len(CIUDADES)] if i <= 24 else r.choice(CIUDADES)
        # Spread spending so that thresholds 300/500/800 always split each city.
        band = (i - 1) // len(CIUDADES) % 4 if i <= 24 else r.randint(0, 3)
        lo, hi = [(40, 290), (310, 490), (510, 790), (810, 2400)][band]
        gasto = Decimal(r.randint(lo * 100, hi * 100)) / 100
        alta = f"2025-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}"
        email = f"{_slug(nombre)}{i}@correo.test"
        # Phone from its own generator so adding it did not change any other value; about one in four is unknown (NULL).
        pr = random.Random(seed * 104729 + i)
        telefono = None if pr.random() < 0.27 else f"6{pr.randint(10_000_000, 99_999_999)}"
        clientes.append((i, nombre, ciudad, email, gasto, alta, telefono))
    productos = [(i + 1, p[0], p[1], Decimal(str(p[2])), r.randint(0, 120)) for i, p in enumerate(PRODUCTOS)]
    pedidos = []
    for i in range(1, 160 + r.randint(0, 40)):
        pedidos.append((i, r.randint(1, n), r.randint(1, len(productos)), f"2026-{r.randint(1, 11):02d}-{r.randint(1, 28):02d}", r.randint(1, 4)))
    return {"clientes": clientes, "productos": productos, "pedidos": pedidos}


RETAIL_DDL = """
CREATE TABLE clientes (
  id          integer PRIMARY KEY,
  nombre      text NOT NULL,
  ciudad      text NOT NULL,
  email       text NOT NULL UNIQUE,
  gasto_total numeric(10,2) NOT NULL CHECK (gasto_total >= 0),
  fecha_alta  date NOT NULL,
  telefono    text
);
CREATE TABLE productos (
  id        integer PRIMARY KEY,
  nombre    text NOT NULL,
  categoria text NOT NULL,
  precio    numeric(8,2) NOT NULL CHECK (precio > 0),
  stock     integer NOT NULL CHECK (stock >= 0)
);
CREATE TABLE pedidos (
  id          integer PRIMARY KEY,
  cliente_id  integer NOT NULL REFERENCES clientes(id),
  producto_id integer NOT NULL REFERENCES productos(id),
  fecha       date NOT NULL,
  cantidad    integer NOT NULL CHECK (cantidad > 0)
);
"""

DATASETS = {"retail": {"ddl": RETAIL_DDL, "rows": retail_rows}}

# ------------------------------------------------------------ competencies ---
COMPETENCIES = {
    "SQL.TABLE": "Tablas, filas y columnas",
    "SQL.PK": "Clave primaria",
    "SQL.SELECT": "SELECT: elegir columnas",
    "SQL.WHERE": "WHERE: filtrar filas",
    "SQL.ORDER": "ORDER BY: ordenar resultados",
    "SQL.LOGIC": "AND, OR y paréntesis",
    "SQL.NULL": "NULL: datos desconocidos",
    "SQL.AGG": "Funciones de agregado",
    "SQL.GROUP": "GROUP BY y HAVING",
    "SQL.FK": "Claves foráneas",
    "SQL.JOIN": "JOIN: unir tablas",
    "SQL.DML": "INSERT, UPDATE y DELETE",
    "SQL.TX": "Transacciones",
}
# Promotion to Junior SQL Developer: the exam passed AND every one of these at the mastery threshold with unassisted evidence.
# SQL.TABLE and SQL.PK are concepts checked in lesson 1 only; everything else is examined.
RANK_1_COMPETENCIES = [k for k in COMPETENCIES if k not in ("SQL.TABLE", "SQL.PK")]
MASTERY_THRESHOLD = 0.90

# ------------------------------------------------------------------ ranks ---
RANKS = [
    ("Database Trainee", "Punto de partida"),
    ("Junior SQL Developer", "Dominar SQL City (≥ 90 %) y aprobar su examen"),
    ("Database Developer", "Modeling Studio y PostgreSQL HQ (desarrollo)"),
    ("Junior DBA", "Linux, administración básica y backups"),
    ("Database Administrator", "Transacciones, rendimiento, seguridad y alta disponibilidad"),
    ("Database Engineer", "Automatización, testing y rendimiento avanzado"),
    ("Senior Database Engineer", "Sistemas distribuidos y una especialización completa"),
    ("Database Architect", "Arquitectura y dos especializaciones"),
    ("Principal Database Engineer", "Capstones e incidentes críticos con nota A"),
]

# -------------------------------------------------------------------- map ---
# kind: lesson | mission | exam. implemented=False → shown as "en construcción" (stage 2+), never faked.
TERRITORIES = [
    {"id": "core", "name": "Core Systems", "tagline": "Cómo funciona un ordenador por dentro", "accent": "#7C9CFF", "stage": 3, "nodes": []},
    {"id": "sql-city", "name": "SQL City", "tagline": "Tu primer distrito: hablar con los datos", "accent": "#3FE0FF", "stage": 1, "nodes": [
        {"id": "sql-l1", "kind": "lesson", "title": "Tu primera base de datos", "implemented": True, "requires_nodes": [], "requires_mastery": [],
         "competencies": ["SQL.TABLE", "SQL.PK", "SQL.SELECT", "SQL.WHERE"], "minutes": 6},
        {"id": "sql-m1", "kind": "mission", "title": "Clientes VIP", "company": "Global Retail", "implemented": True,
         "requires_nodes": ["sql-l1"], "requires_mastery": [], "competencies": ["SQL.SELECT", "SQL.WHERE", "SQL.ORDER"], "minutes": 8},
        {"id": "sql-l2", "kind": "lesson", "title": "Filtros profesionales: AND, OR y NULL", "implemented": True,
         "requires_nodes": ["sql-m1"], "requires_mastery": [], "competencies": ["SQL.LOGIC", "SQL.NULL", "SQL.WHERE"], "minutes": 8},
        {"id": "sql-l3", "kind": "lesson", "title": "Contar y agrupar", "implemented": True,
         "requires_nodes": ["sql-l2"], "requires_mastery": [], "competencies": ["SQL.AGG", "SQL.GROUP"], "minutes": 8},
        {"id": "sql-l4", "kind": "lesson", "title": "Conectar tablas con JOIN", "implemented": True,
         "requires_nodes": ["sql-l3"], "requires_mastery": [], "competencies": ["SQL.FK", "SQL.JOIN"], "minutes": 10},
        {"id": "sql-l5", "kind": "lesson", "title": "Modificar datos sin romper nada", "implemented": True,
         "requires_nodes": ["sql-l4"], "requires_mastery": [], "competencies": ["SQL.DML", "SQL.TX"], "minutes": 9},
        {"id": "sql-exam", "kind": "exam", "title": "Examen de SQL City", "implemented": True,
         "requires_nodes": ["sql-l5"], "requires_mastery": [], "competencies": RANK_1_COMPETENCIES, "minutes": 15},
    ]},
    {"id": "modeling", "name": "Modeling Studio", "tagline": "Diseñar datos que no se rompen", "accent": "#A98BFF", "stage": 5, "nodes": []},
    {"id": "postgres-hq", "name": "PostgreSQL Headquarters", "tagline": "El motor por dentro: índices, planes, MVCC", "accent": "#4F8CFF", "stage": 5, "nodes": []},
    {"id": "security", "name": "Database Security Center", "tagline": "Permisos, cifrado y ataques controlados", "accent": "#FF5C7A", "stage": 6, "nodes": []},
    {"id": "nosql", "name": "NoSQL District", "tagline": "Documentos, claves, columnas y búsqueda", "accent": "#38E8A0", "stage": 7, "nodes": []},
    {"id": "reliability", "name": "Reliability Ops", "tagline": "Backups, réplicas y observabilidad", "accent": "#FFC45C", "stage": 8, "nodes": []},
    {"id": "cloud", "name": "Cloud Infrastructure", "tagline": "AWS, Azure, Google Cloud, Docker, Kubernetes", "accent": "#5CC8FF", "stage": 9, "nodes": []},
    {"id": "data-eng", "name": "Data Engineering Lab", "tagline": "Pipelines, Kafka, Spark, Airflow, dbt", "accent": "#FF9F5C", "stage": 10, "nodes": []},
    {"id": "distributed", "name": "Distributed Systems", "tagline": "Replicación, sharding y consenso", "accent": "#C77DFF", "stage": 11, "nodes": []},
    {"id": "architecture", "name": "Architecture Summit", "tagline": "Microservicios, eventos, CQRS", "accent": "#E8F3FF", "stage": 12, "nodes": []},
    {"id": "ai-lab", "name": "AI Data Lab", "tagline": "Embeddings, pgvector y RAG", "accent": "#7CFFCB", "stage": 12, "nodes": []},
]
NODES = {n["id"]: n for t in TERRITORIES for n in t["nodes"]}

# --------------------------------------------------------------- lesson 1 ---
# Step types: say | table | tap_column | tap_row | choice | builder | sql | summary
LESSON_1 = {
    "id": "sql-l1", "title": "Tu primera base de datos", "dataset": "retail",
    "steps": [
        {"id": "hello", "type": "say", "expression": "happy",
         "text": "¡Hola! Soy NOVA, tu instructora. No necesitas saber nada de bases de datos: empezamos desde cero."},
        {"id": "store", "type": "say", "expression": "explain", "visual": "store",
         "text": "Imagina que tienes una tienda. Necesitas apuntar a tus clientes: su nombre, su ciudad, su email…"},
        {"id": "sheet", "type": "say", "expression": "explain", "visual": "sheet",
         "text": "Una tabla es como una hoja muy ordenada donde guardamos esa información. Y una base de datos es el lugar que guarda muchas tablas."},
        {"id": "real", "type": "table", "expression": "neutral", "sql": "SELECT id, nombre, ciudad FROM clientes ORDER BY id LIMIT 6",
         "text": "Esta es una tabla de verdad, sacada ahora mismo de PostgreSQL: la tabla clientes de Global Retail."},
        {"id": "col", "type": "tap_column", "expression": "thinking", "sql": "SELECT id, nombre, ciudad FROM clientes ORDER BY id LIMIT 6",
         "text": "Las columnas son los datos que guardamos de cada cliente. Toca la columna que dice dónde vive cada cliente."},
        {"id": "row", "type": "tap_row", "expression": "thinking", "sql": "SELECT id, nombre, ciudad FROM clientes ORDER BY id LIMIT 6",
         "text": "Cada fila es un cliente completo. Toca la fila del cliente con id 3."},
        {"id": "pk", "type": "choice", "expression": "thinking",
         "text": "Dos clientes podrían llamarse igual o vivir en la misma ciudad. ¿Qué columna identifica a cada cliente sin repetirse nunca?",
         "options": [{"id": "id", "label": "id"}, {"id": "nombre", "label": "nombre"}, {"id": "ciudad", "label": "ciudad"}]},
        {"id": "select", "type": "say", "expression": "explain", "visual": "select",
         "text": "Para pedir datos usamos SQL. SELECT significa «muéstrame», FROM dice «de qué tabla» y WHERE pone una condición."},
        {"id": "build", "type": "builder", "expression": "neutral",
         "text": "Constrúyelo con fichas: consigue solo los nombres de los clientes que viven en Sevilla. Verás cómo el motor recorre las filas.",
         "table": "clientes", "columns": ["id", "nombre", "ciudad", "email"], "filter_column": "ciudad", "filter_values": CIUDADES},
        {"id": "write", "type": "sql", "expression": "thinking",
         "text": "Ahora escríbelo tú. Pide los nombres de los clientes de Bilbao. Pista: el texto va entre comillas simples.",
         "starter": "SELECT nombre\nFROM clientes\nWHERE ciudad = "},
        {"id": "done", "type": "summary", "expression": "celebrate",
         "text": "¡Lo has conseguido! Ya sabes leer una tabla y pedirle datos a una base de datos real.",
         "points": ["Una tabla guarda datos en filas (cada cliente) y columnas (cada dato).",
                    "La clave primaria identifica cada fila sin repetirse: aquí, id.",
                    "SELECT columnas FROM tabla WHERE condición pide datos al motor."],
         "next": "Global Retail te espera con tu primera misión."},
    ],
}
from .city import CITY_KEYS, CITY_LESSONS, EXAM  # noqa: E402  (stage 2 content; needs nothing from this module)

LESSONS = {"sql-l1": LESSON_1, **CITY_LESSONS}

# Server-side answer keys (never serialised to clients).
LESSON_KEYS = {
    ("sql-l1", "col"): {"answer": "ciudad", "competencies": ["SQL.TABLE"],
                        "wrong": "Esa columna guarda otro dato. Busca la que contiene nombres de ciudades, como Madrid o Sevilla."},
    ("sql-l1", "row"): {"answer": "3", "competencies": ["SQL.TABLE"],
                        "wrong": "Fíjate en la primera columna, id: es el número que identifica a cada cliente. Busca el 3."},
    ("sql-l1", "pk"): {"answer": "id", "competencies": ["SQL.PK"],
                       "feedback": {"nombre": "Dos clientes pueden llamarse igual, así que el nombre podría repetirse.",
                                    "ciudad": "Muchos clientes viven en la misma ciudad: se repite constantemente."},
                       "right": "Exacto. Esa columna es la clave primaria: nunca se repite y nunca está vacía."},
    ("sql-l1", "build"): {"competencies": ["SQL.SELECT", "SQL.WHERE"]},
    ("sql-l1", "write"): {"competencies": ["SQL.SELECT", "SQL.WHERE"],
                          "reference": "SELECT nombre FROM clientes WHERE ciudad = 'Bilbao'", "order_col": None, "dataset": "retail"},
    **CITY_KEYS,
}

# -------------------------------------------------------------- mission 1 ---
MISSION_1 = {
    "id": "sql-m1", "title": "Clientes VIP", "company": "Global Retail", "dataset": "retail", "time_limit_s": 480, "budget": 1000,
    "competencies": ["SQL.SELECT", "SQL.WHERE", "SQL.ORDER"],
    "people": {"client": {"name": "Laura Méndez", "role": "Directora de CRM", "initials": "LM"}},
    "variants": {"ciudad": ["Madrid", "Barcelona", "Valencia"], "umbral": [300, 500, 800]},
}


def mission_variant(rng: random.Random) -> dict:
    v = MISSION_1["variants"]
    return {"ciudad": rng.choice(v["ciudad"]), "umbral": rng.choice(v["umbral"])}


def mission_reference(v: dict) -> str:
    ciudad = v["ciudad"].replace("'", "''")
    return f"SELECT nombre, email, gasto_total FROM clientes WHERE ciudad = '{ciudad}' AND gasto_total > {int(v['umbral'])} ORDER BY gasto_total DESC"


def mission_brief(v: dict) -> dict:
    c, u = v["ciudad"], v["umbral"]
    return {
        "meeting": [
            {"from": "client", "text": f"Hola, soy Laura, de CRM. Vamos a invitar a nuestros mejores clientes de {c} a la inauguración de la tienda."},
            {"from": "client", "text": f"Necesito su nombre y su email, y cuánto han gastado. Solo los que hayan gastado más de {u} €."},
            {"from": "client", "text": "Ah, y ordénalos de mayor a menor gasto: invitaremos primero a los de arriba."},
        ],
        "decision": {"text": "Antes de abrir el laboratorio, ¿qué haces primero?", "options": [
            {"id": "explore", "label": "Mirar cómo es la tabla clientes"},
            {"id": "guess", "label": "Escribir la consulta directamente"},
            {"id": "ask", "label": "Preguntar si «más de» incluye exactamente esa cantidad"}]},
        "objectives": [f"Columnas: nombre, email, gasto_total", f"Solo clientes de {c}", f"Gasto total mayor que {u} €",
                       "Ordenados de mayor a menor gasto"],
        "ticket": f"GR-{1040 + u // 100}",
    }


MEETING_FEEDBACK = {
    "explore": ("happy", "Muy buen hábito: un ingeniero mira la estructura antes de tocar nada. Tienes el explorador en el laboratorio."),
    "guess": ("concerned", "Funciona a veces, pero los profesionales primero miran la tabla. Te recomiendo abrir el explorador."),
    "ask": ("happy", "¡Pregunta de profesional! Laura confirma: «más de» significa estrictamente mayor, sin incluir el valor exacto."),
}

# Socratic hints: never the full solution.
MISSION_HINTS = [
    lambda v: "¿Qué tres columnas pide Laura? Empieza por un SELECT con esas columnas FROM clientes y ejecútalo.",
    lambda v: f"Necesitas dos condiciones a la vez. ¿Qué palabra une dos condiciones en WHERE para que se cumplan ambas? Recuerda: '{v['ciudad']}' va entre comillas.",
    lambda v: "Esqueleto (completa los huecos):\nSELECT nombre, email, gasto_total\nFROM clientes\nWHERE ciudad = '___' AND gasto_total ___ ___\nORDER BY ___ ___;",
]

ACHIEVEMENTS = {
    "first_query": ("Primera consulta", "Ejecutaste tu primera consulta en PostgreSQL"),
    "first_lesson": ("Primer paso", "Completaste tu primera lección"),
    "first_mission": ("Contratado", "Completaste tu primera misión"),
    "no_hints": ("Sin red", "Completaste una misión sin pistas"),
    "debugger": ("Depurador", "Corregiste un error y lo resolviste"),
    "careful": ("Mirar antes de tocar", "Exploraste la estructura antes de resolver"),
    "city_lessons": ("Ciudadano de SQL City", "Completaste las cinco lecciones de SQL City"),
    "city_exam": ("Examen superado", "Aprobaste el examen de SQL City"),
    "perfect_exam": ("Matrícula", "Acertaste todas las tareas del examen"),
    "rank_junior": ("Junior SQL Developer", "Ascendiste a tu primer puesto profesional"),
}
