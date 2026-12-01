"""Database Engine: esquema SQL a partir de la especificación, migraciones y análisis.

* ``initial_statements``: tablas en orden de dependencias, claves foráneas, ``CHECK`` de
  opciones, ``UNIQUE`` e índices en claves foráneas y estado.
* ``diff``: compara dos especificaciones. Lo **aditivo** (tabla nueva, columna nueva opcional,
  índice) se migra solo. Lo **destructivo** (borrar tabla o columna, cambiar tipo, columna nueva
  obligatoria sin valor) se lista aparte: nunca se aplica sin autorización explícita, y la
  aplicación generada hace una copia de seguridad antes de migrar.
* ``explain``: plan de consulta de SQLite para los listados (¿usan índice o recorren la tabla?).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stanley.dev.architect import SQL_TYPES
from stanley.dev.spec import EntitySpec, ProductSpec


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def ordered(spec: ProductSpec) -> list[EntitySpec]:
    """Entidades en orden de dependencias (las referenciadas primero)."""
    done: list[EntitySpec] = []
    pending = list(spec.entities)
    while pending:
        progress = False
        for entity in list(pending):
            refs = {f.reference for f in entity.fields if f.type == "reference"} - {entity.name}
            if refs <= {e.name for e in done}:
                done.append(entity)
                pending.remove(entity)
                progress = True
        if not progress:  # referencias circulares: se crean igual (SQLite no valida al crear)
            done += pending
            break
    return done


def column_sql(f: Any, spec: ProductSpec) -> str:
    tables = {e.name: e.plural for e in spec.entities}
    parts = [f.name, SQL_TYPES[f.type]]
    if f.required:
        parts.append("NOT NULL")
    if f.unique:
        parts.append("UNIQUE")
    if f.type == "choice":
        options = ", ".join(_quote(c) for c in f.choices)
        parts.append(f"CHECK ({f.name} IN ({options}))")
    if f.type == "user":
        parts.append("REFERENCES users(id) ON DELETE SET NULL")
    if f.type == "reference":
        parts.append(f"REFERENCES {tables[f.reference]}(id) ON DELETE RESTRICT")
    return " ".join(parts)


def table_statements(entity: EntitySpec, spec: ProductSpec) -> list[str]:
    columns = ["id INTEGER PRIMARY KEY AUTOINCREMENT"]
    columns += [column_sql(f, spec) for f in entity.fields]
    if entity.states:
        states = ", ".join(_quote(s) for s in entity.states)
        columns.append(
            f"estado TEXT NOT NULL DEFAULT {_quote(entity.initial_state or '')} "
            f"CHECK (estado IN ({states}))"
        )
    columns += ["creado TEXT NOT NULL", "actualizado TEXT NOT NULL"]
    statements = [f"CREATE TABLE {entity.plural} ({', '.join(columns)})"]
    for name in index_columns(entity):
        statements.append(f"CREATE INDEX ix_{entity.plural}_{name} ON {entity.plural}({name})")
    return statements


def index_columns(entity: EntitySpec) -> list[str]:
    cols = [f.name for f in entity.fields if f.type in {"user", "reference"}]
    return cols + (["estado"] if entity.states else [])


def initial_statements(spec: ProductSpec) -> list[str]:
    return [s for entity in ordered(spec) for s in table_statements(entity, spec)]


@dataclass
class SchemaDiff:
    statements: list[str] = field(default_factory=list)
    destructive: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.statements and not self.destructive


def _diff_entity(old: EntitySpec, entity: EntitySpec, new: ProductSpec, out: SchemaDiff) -> None:
    old_fields = {f.name: f for f in old.fields}
    for f in entity.fields:
        previous = old_fields.get(f.name)
        if previous is None and (f.required or f.unique):
            out.destructive.append(
                f"{entity.plural}.{f.name}: columna nueva obligatoria o única (requiere valores "
                "para los registros existentes)"
            )
        elif previous is None:
            out.statements.append(f"ALTER TABLE {entity.plural} ADD COLUMN {column_sql(f, new)}")
        elif (previous.type, previous.required, tuple(previous.choices)) != (
            f.type,
            f.required,
            tuple(f.choices),
        ):
            out.destructive.append(
                f"{entity.plural}.{f.name}: cambio de tipo, obligatoriedad u opciones (requiere "
                "reconstruir la tabla)"
            )
    for removed in old_fields.keys() - {f.name for f in entity.fields}:
        out.destructive.append(f"{entity.plural}.{removed}: eliminar columna (datos)")
    if list(entity.states) != list(old.states):
        out.destructive.append(f"{entity.plural}: cambio de estados del flujo")
    old_indexes = set(index_columns(old))
    for col in index_columns(entity):
        if col not in old_indexes and col in old_fields:
            out.statements.append(
                f"CREATE INDEX ix_{entity.plural}_{col} ON {entity.plural}({col})"
            )


def diff(old: ProductSpec, new: ProductSpec) -> SchemaDiff:
    result = SchemaDiff()
    before = {e.name: e for e in old.entities}
    after = {e.name: e for e in new.entities}
    for name in before.keys() - after.keys():
        result.destructive.append(f"Eliminar la tabla {before[name].plural} (se pierden datos)")
    for entity in ordered(new):
        if entity.name in before:
            _diff_entity(before[entity.name], entity, new, result)
        else:
            result.statements += table_statements(entity, new)
    return result


def explain(db_path: Path, spec: ProductSpec) -> list[dict[str, Any]]:
    """Plan de las consultas de listado (solo lectura)."""
    report = []
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        for entity in spec.entities:
            for col in index_columns(entity):
                sql = f"SELECT * FROM {entity.plural} WHERE {col} = ? ORDER BY id DESC"  # noqa: S608
                plan = " | ".join(
                    str(row[-1]) for row in conn.execute(f"EXPLAIN QUERY PLAN {sql}", (1,))
                )
                report.append(
                    {
                        "query": sql,
                        "plan": plan,
                        "uses_index": "USING INDEX" in plan or "USING COVERING INDEX" in plan,
                    }
                )
    finally:
        conn.close()
    return report
