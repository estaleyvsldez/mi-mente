"""Lógica de la aplicación: usuarios y sesiones, validación, permisos por rol, flujos de estado,
campos calculados y estadísticas.

Todos los **valores** van como parámetros. Los nombres de tablas y columnas que aparecen en el
texto del SQL salen del dominio generado (identificadores validados), nunca de la petición: por eso
los avisos S608 están anotados.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from .db import Database, now
from .esquema import Campo, Dominio, Entidad, Migracion, Record, Rol, calcular
from .seguridad import MIN_PASSWORD, SESSION_HOURS, hash_password, new_token, token_hash
from .seguridad import verify_password as check_password

EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,20}$")
MAX_TEXT, MAX_LONGTEXT = 500, 5000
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


class AppError(Exception):
    status = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class Invalid(AppError):
    status = 400


class Unauthorized(AppError):
    status = 401


class Forbidden(AppError):
    status = 403


class NotFound(AppError):
    status = 404


class Conflict(AppError):
    status = 409


User = dict[str, Any]


def base_migration() -> Migracion:
    return Migracion(
        1,
        "usuarios y sesiones",
        (
            "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE, "
            "nombre TEXT NOT NULL, rol TEXT NOT NULL, password TEXT NOT NULL, "
            "activo INTEGER NOT NULL DEFAULT 1, creado TEXT NOT NULL)",
            "CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL "
            "REFERENCES users(id) ON DELETE CASCADE, expira TEXT NOT NULL)",
            "CREATE INDEX ix_sessions_user ON sessions(user_id)",
        ),
    )


class Servicios:
    def __init__(self, db: Database, dominio: Dominio) -> None:
        self.db = db
        self.dominio = dominio

    # --- usuarios y sesiones -------------------------------------------------------------------
    def register(
        self, email: str, nombre: str, password: str, rol: str, *, by_admin: bool = False
    ) -> User:
        role = self.dominio.rol(rol)
        if role is None:
            raise Invalid("Rol desconocido")
        if not by_admin and (role.admin or not role.self_register):
            raise Forbidden("Ese rol no puede registrarse por su cuenta")
        email = email.strip().lower()
        if not EMAIL.fullmatch(email):
            raise Invalid("Correo no válido")
        if not nombre.strip() or len(nombre) > 100:
            raise Invalid("El nombre es obligatorio (máximo 100 caracteres)")
        if len(password) < MIN_PASSWORD or len(password) > 256:
            raise Invalid(f"La contraseña debe tener entre {MIN_PASSWORD} y 256 caracteres")
        try:
            with self.db.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO users (email, nombre, rol, password, creado) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (email, nombre.strip(), rol, hash_password(password), now()),
                )
        except Exception as exc:
            if "UNIQUE" in str(exc):
                raise Conflict("Ya existe una cuenta con ese correo") from exc
            raise
        return self.user(int(cur.lastrowid or 0))

    def user(self, user_id: int) -> User:
        row = self.db.one(
            "SELECT id, email, nombre, rol, activo, creado FROM users WHERE id = ?", (user_id,)
        )
        if row is None:
            raise NotFound("Usuario no encontrado")
        return row

    def login(self, email: str, password: str) -> tuple[str, User]:
        row = self.db.one("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))
        if row is None or not check_password(password, row["password"]) or not row["activo"]:
            raise Unauthorized("Correo o contraseña incorrectos")
        token = new_token()
        expires = datetime.now(UTC) + timedelta(hours=SESSION_HOURS)
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, expira) VALUES (?, ?, ?)",
                (token_hash(token), row["id"], expires.isoformat()),
            )
        return token, self.user(row["id"])

    def authenticate(self, token: str) -> User:
        row = self.db.one(
            "SELECT u.id, u.email, u.nombre, u.rol, u.activo, s.expira FROM sessions s "
            "JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
            (token_hash(token),),
        )
        if row is None or not row["activo"] or row["expira"] <= datetime.now(UTC).isoformat():
            raise Unauthorized("Sesión no válida o caducada")
        row.pop("expira")
        return row

    def logout(self, token: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))

    def purge_sessions(self) -> int:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM sessions WHERE expira <= ?", (datetime.now(UTC).isoformat(),)
            )
        return int(cur.rowcount)

    def users(self, actor: User) -> list[User]:
        self._require_admin(actor)
        return self.db.query("SELECT id, email, nombre, rol, activo, creado FROM users ORDER BY id")

    def update_user(self, actor: User, user_id: int, data: dict[str, Any]) -> User:
        self._require_admin(actor)
        if user_id == actor["id"]:
            raise Conflict("No puedes cambiar tu propia cuenta desde aquí")
        target = self.user(user_id)
        rol = data.get("rol", target["rol"])
        if self.dominio.rol(str(rol)) is None:
            raise Invalid("Rol desconocido")
        activo = 1 if data.get("activo", bool(target["activo"])) else 0
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE users SET rol = ?, activo = ? WHERE id = ?", (rol, activo, user_id)
            )
            if not activo:
                conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        return self.user(user_id)

    def _require_admin(self, actor: User) -> None:
        if actor["rol"] != self.dominio.admin_role:
            raise Forbidden("Solo el administrador")

    # --- validación ----------------------------------------------------------------------------
    def _value(self, entity: Entidad, f: Campo, value: Any, actor: User) -> Any:
        if value is None or value == "":
            return None
        checks = {
            "text": lambda v: isinstance(v, str) and len(v) <= MAX_TEXT,
            "longtext": lambda v: isinstance(v, str) and len(v) <= MAX_LONGTEXT,
            "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
            "decimal": lambda v: isinstance(v, int | float) and not isinstance(v, bool),
            "boolean": lambda v: isinstance(v, bool),
            "email": lambda v: isinstance(v, str) and bool(EMAIL.fullmatch(v)),
            "choice": lambda v: v in f.choices,
        }
        if f.type in checks and not checks[f.type](value):
            raise Invalid(f"{f.label}: valor no válido")
        if f.type == "date":
            try:
                date.fromisoformat(str(value))
            except ValueError as exc:
                raise Invalid(f"{f.label}: fecha no válida (AAAA-MM-DD)") from exc
        if f.type == "datetime":
            try:
                datetime.fromisoformat(str(value))
            except ValueError as exc:
                raise Invalid(f"{f.label}: fecha y hora no válidas") from exc
        if f.type == "reference":
            target = next(e for e in self.dominio.entities if e.name == f.reference)
            if not isinstance(value, int) or isinstance(value, bool):
                raise Invalid(f"{f.label}: referencia no válida")
            self.get(target, value, actor)  # existe y la persona puede verlo
        if f.type == "boolean":
            return 1 if value else 0
        return value

    def _clean(
        self, entity: Entidad, data: dict[str, Any], actor: User, *, partial: bool
    ) -> Record:
        unknown = set(data) - {f.name for f in entity.fields}
        if unknown:
            raise Invalid(f"Campos desconocidos: {', '.join(sorted(unknown))}")
        clean: Record = {}
        for f in entity.fields:
            if f.auto or f.type == "user":
                continue  # los rellena el servidor (o una acción del flujo)
            if f.name in data:
                clean[f.name] = self._value(entity, f, data[f.name], actor)
            if not partial and f.required and clean.get(f.name) is None:
                raise Invalid(f"{f.label} es obligatorio")
            if partial and f.required and f.name in data and clean[f.name] is None:
                raise Invalid(f"{f.label} es obligatorio")
        return clean

    # --- permisos y visibilidad ----------------------------------------------------------------
    @staticmethod
    def _user_fields(entity: Entidad) -> list[str]:
        return [f.name for f in entity.fields if f.type == "user"]

    def _visibility(self, entity: Entidad, actor: User) -> tuple[str, list[Any]]:
        rule = entity.visibility.get(actor["rol"])
        if rule is None:
            raise Forbidden(f"Tu rol no tiene acceso a {entity.label_plural}")
        if rule == "all":
            return "1 = 1", []
        own = [f"{name} = ?" for name in self._user_fields(entity)] or ["0 = 1"]
        params: list[Any] = [actor["id"]] * (len(own) if self._user_fields(entity) else 0)
        clause = "(" + " OR ".join(own) + ")"
        if rule == "own_or_open" and entity.initial_state:
            clause = f"({clause} OR estado = ?)"
            params.append(entity.initial_state)
        return clause, params

    def _is_owner(self, entity: Entidad, record: Record, actor: User) -> bool:
        if not entity.owner_field:
            return False
        return bool(record.get(entity.owner_field) == actor["id"])

    @staticmethod
    def _role_in(actor: User, roles: tuple[str, ...], what: str) -> None:
        if actor["rol"] not in roles:
            raise Forbidden(f"Tu rol no puede {what}")

    # --- lectura -------------------------------------------------------------------------------
    def _decorate(self, entity: Entidad, rows: list[Record]) -> list[Record]:
        user_ids = {r[f] for r in rows for f in self._user_fields(entity) if r.get(f)}
        names: dict[int, str] = {}
        if user_ids:
            marks = ",".join("?" * len(user_ids))
            names = {
                u["id"]: u["nombre"]
                for u in self.db.query(
                    f"SELECT id, nombre FROM users WHERE id IN ({marks})",  # noqa: S608
                    list(user_ids),
                )
            }
        for row in rows:
            for name in self._user_fields(entity):
                row[f"{name}_nombre"] = names.get(row.get(name) or 0)
            for f in entity.fields:
                if f.type == "boolean" and row.get(f.name) is not None:
                    row[f.name] = bool(row[f.name])
            for name, (_, fn) in entity.computed.items():
                row[name] = calcular(fn, row)  # type: ignore[arg-type]
        return rows

    def list(
        self,
        entity: Entidad,
        actor: User,
        *,
        estado: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Record]:
        clause, params = self._visibility(entity, actor)
        if estado:
            if estado not in entity.states:
                raise Invalid("Estado desconocido")
            clause += " AND estado = ?"
            params.append(estado)
        rows = self.db.query(
            f"SELECT * FROM {entity.plural} WHERE {clause} ORDER BY id DESC LIMIT ? OFFSET ?",  # noqa: S608
            [*params, max(1, min(limit, 500)), max(0, offset)],
        )
        return self._decorate(entity, rows)

    def get(self, entity: Entidad, record_id: int, actor: User) -> Record:
        clause, params = self._visibility(entity, actor)
        row = self.db.one(
            f"SELECT * FROM {entity.plural} WHERE id = ? AND {clause}",  # noqa: S608
            [record_id, *params],
        )
        if row is None:
            raise NotFound(f"{entity.label} no encontrado")
        return self._decorate(entity, [row])[0]

    # --- escritura -----------------------------------------------------------------------------
    def create(self, entity: Entidad, data: dict[str, Any], actor: User) -> Record:
        self._role_in(actor, entity.create_roles, f"crear {entity.label_plural.lower()}")
        values = self._clean(entity, data, actor, partial=False)
        for f in entity.fields:
            if f.auto == "current_user":
                values[f.name] = actor["id"]
            elif f.auto == "now":
                values[f.name] = now()
        if entity.states:
            values["estado"] = entity.initial_state
        values["creado"] = values["actualizado"] = now()
        columns = ", ".join(values)
        marks = ", ".join("?" * len(values))
        try:
            with self.db.transaction() as conn:
                cur = conn.execute(
                    f"INSERT INTO {entity.plural} ({columns}) VALUES ({marks})",  # noqa: S608
                    list(values.values()),
                )
        except Exception as exc:
            if "UNIQUE" in str(exc):
                raise Conflict("Ya existe un registro con ese valor único") from exc
            raise
        return self.get(entity, int(cur.lastrowid or 0), actor)

    def update(self, entity: Entidad, record_id: int, data: dict[str, Any], actor: User) -> Record:
        self._role_in(actor, entity.edit_roles, f"modificar {entity.label_plural.lower()}")
        record = self.get(entity, record_id, actor)
        rule = entity.visibility.get(actor["rol"])
        if rule != "all" and not self._is_owner(entity, record, actor):
            raise Forbidden("Solo puedes modificar tus propios registros")
        values = self._clean(entity, data, actor, partial=True)
        if not values:
            return record
        values["actualizado"] = now()
        sets = ", ".join(f"{name} = ?" for name in values)
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    f"UPDATE {entity.plural} SET {sets} WHERE id = ?",  # noqa: S608
                    [*values.values(), record_id],
                )
        except Exception as exc:
            if "UNIQUE" in str(exc):
                raise Conflict("Ya existe un registro con ese valor único") from exc
            raise
        return self.get(entity, record_id, actor)

    def delete(self, entity: Entidad, record_id: int, actor: User) -> None:
        self._role_in(actor, entity.delete_roles, f"eliminar {entity.label_plural.lower()}")
        record = self.get(entity, record_id, actor)
        rule = entity.visibility.get(actor["rol"])
        if rule != "all" and not self._is_owner(entity, record, actor):
            raise Forbidden("Solo puedes eliminar tus propios registros")
        try:
            with self.db.transaction() as conn:
                conn.execute(f"DELETE FROM {entity.plural} WHERE id = ?", (record_id,))  # noqa: S608
        except Exception as exc:
            if "FOREIGN KEY" in str(exc):
                raise Conflict("No se puede eliminar: otros registros lo usan") from exc
            raise

    def transition(self, entity: Entidad, record_id: int, name: str, actor: User) -> Record:
        t = entity.transicion(name)
        if t is None:
            raise NotFound("Acción desconocida")
        self._role_in(actor, t.roles, t.label.lower())
        record = self.get(entity, record_id, actor)
        if t.only_owner and not self._is_owner(entity, record, actor):
            raise Forbidden("Solo quien lo creó puede hacerlo")
        if t.require_user and record.get(t.require_user) != actor["id"]:
            raise Forbidden("Solo la persona asignada puede hacerlo")
        sets, params = ["estado = ?", "actualizado = ?"], [t.to_state, now()]
        if t.assign_user:
            sets.append(f"{t.assign_user} = ?")
            params.append(actor["id"])
        with self.db.transaction() as conn:
            # Comprobación y cambio en la misma transacción: dos peticiones simultáneas no pueden
            # aplicar la misma acción dos veces (p. ej. aceptar un viaje ya aceptado).
            marks = ",".join("?" * len(t.from_states))
            cur = conn.execute(
                f"UPDATE {entity.plural} SET {', '.join(sets)} "  # noqa: S608
                f"WHERE id = ? AND estado IN ({marks})",
                [*params, record_id, *t.from_states],
            )
            if cur.rowcount == 0:
                raise Conflict(f"No se puede «{t.label}» desde el estado «{record['estado']}»")
        return self.get(entity, record_id, actor)

    # --- panel ---------------------------------------------------------------------------------
    def stats(self, actor: User) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for entity in self.dominio.entities:
            if actor["rol"] not in entity.visibility:
                continue
            rows = self.list(entity, actor, limit=500)
            item: dict[str, Any] = {"label": entity.label_plural, "total": len(rows)}
            if entity.states:
                item["por_estado"] = {
                    s: sum(1 for r in rows if r.get("estado") == s) for s in entity.states
                }
            item["sumas"] = {
                name: round(sum(float(r[name]) for r in rows if r.get(name) is not None), 6)
                for name in entity.stats
            }
            result[entity.plural] = item
        if actor["rol"] == self.dominio.admin_role:
            result["usuarios"] = {
                r["rol"]: r["n"]
                for r in self.db.query("SELECT rol, COUNT(*) AS n FROM users GROUP BY rol")
            }
        return result

    def meta(self) -> dict[str, Any]:
        def role(r: Rol) -> dict[str, Any]:
            return {
                "name": r.name,
                "label": r.label,
                "admin": r.admin,
                "self_register": r.self_register,
            }

        return {
            "name": self.dominio.name,
            "roles": [role(r) for r in self.dominio.roles],
            "entities": [
                {
                    "name": e.name,
                    "plural": e.plural,
                    "label": e.label,
                    "label_plural": e.label_plural,
                    "fields": [f.__dict__ | {"choices": list(f.choices)} for f in e.fields],
                    "create_roles": list(e.create_roles),
                    "edit_roles": list(e.edit_roles),
                    "delete_roles": list(e.delete_roles),
                    "visibility": e.visibility,
                    "states": list(e.states),
                    "transitions": [
                        t.__dict__ | {"from_states": list(t.from_states), "roles": list(t.roles)}
                        for t in e.transitions
                    ],
                    "computed": [
                        {"name": n, "label": label} for n, (label, _) in e.computed.items()
                    ],
                    "stats": list(e.stats),
                }
                for e in self.dominio.entities
            ],
        }
