"""Real PostgreSQL labs (Tier 1): one database + one unprivileged role per session, in a separate lab cluster.

Isolation model (see docs/LAB_SYSTEM.md §3 and docs/GAME_DESIGN_2.md §7):
* The lab cluster holds no platform data. Players connect as their own role, never as the admin.
* Roles: NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS, CONNECTION LIMIT 3.
* CONNECT on every database is revoked from PUBLIC and granted only to the owner role of that session.
* A server-side watchdog cancels any statement that runs too long, even if the player changes statement_timeout.
* Results are capped in rows and bytes. Superuser-only limits (temp_file_limit…) are set in the cluster config.
"""

from __future__ import annotations

import datetime as dt
import decimal
import hashlib
import hmac
import json
import threading
import time
import uuid
from dataclasses import dataclass

import psycopg
from psycopg import sql

from .config import settings
from .content import DATASET_VERSION, DATASETS, HIDDEN_SEEDS, VISIBLE_SEED

TPL_OWNER = "lab_tpl_owner"


def template_name(dataset: str, seed: int) -> str:
    return f"tpl_{dataset}_{DATASET_VERSION}_s{seed}"


def _admin(dbname: str = "postgres") -> psycopg.Connection:
    return psycopg.connect(settings.lab_admin_dsn, dbname=dbname, autocommit=True)


def role_password(role: str) -> str:
    """Derived from a server secret: never stored, never sent to the client."""
    return hmac.new(settings.lab_secret.encode(), role.encode(), hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- bootstrap ---
def bootstrap() -> None:
    with _admin() as c:
        c.execute("REVOKE CONNECT ON DATABASE postgres FROM PUBLIC")
        c.execute("REVOKE CONNECT ON DATABASE template1 FROM PUBLIC")
        if not c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (TPL_OWNER,)).fetchone():
            c.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(TPL_OWNER)))
        for ds in DATASETS:
            for seed in (VISIBLE_SEED, *HIDDEN_SEEDS):
                _ensure_template(c, ds, seed)


def _ensure_template(admin: psycopg.Connection, dataset: str, seed: int) -> None:
    name = template_name(dataset, seed)
    if admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
        return
    admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    admin.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name)))
    spec = DATASETS[dataset]
    with _admin(name) as t:
        t.execute(sql.SQL("GRANT CREATE, USAGE ON SCHEMA public TO {}").format(sql.Identifier(TPL_OWNER)))
        with t.transaction():
            t.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(TPL_OWNER)))
            t.execute(spec["ddl"])
            for table, rows in spec["rows"](seed).items():
                if not rows:
                    continue
                ph = sql.SQL(", ").join(sql.Placeholder() * len(rows[0]))
                q = sql.SQL("INSERT INTO {} VALUES ({})").format(sql.Identifier(table), ph)
                with t.cursor() as cur:
                    cur.executemany(q, rows)
        t.execute("ANALYZE")
    admin.execute(sql.SQL("ALTER DATABASE {} WITH ALLOW_CONNECTIONS false IS_TEMPLATE true").format(sql.Identifier(name)))


# ----------------------------------------------------------------- sessions ---
@dataclass
class LabDb:
    db: str
    role: str


def new_names() -> LabDb:
    h = uuid.uuid4().hex[:16]
    return LabDb(db=f"lab_{h}", role=f"lr_{h}")


def create_role(role: str) -> None:
    with _admin() as c:
        c.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS "
                          "NOINHERIT CONNECTION LIMIT 3").format(sql.Identifier(role), sql.Literal(role_password(role))))


def create_db(lab: LabDb, dataset: str, seed: int) -> None:
    with _admin() as c:
        c.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(sql.Identifier(lab.db), sql.Identifier(template_name(dataset, seed))))
        c.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(lab.db)))
        c.execute(sql.SQL("GRANT CONNECT, TEMPORARY ON DATABASE {} TO {}").format(sql.Identifier(lab.db), sql.Identifier(lab.role)))
    with _admin(lab.db) as d:
        # The player owns every object of their own copy, so later missions can CREATE INDEX, ALTER TABLE, etc.
        d.execute(sql.SQL("REASSIGN OWNED BY {} TO {}").format(sql.Identifier(TPL_OWNER), sql.Identifier(lab.role)))
        d.execute(sql.SQL("REVOKE ALL ON SCHEMA public FROM {}").format(sql.Identifier(TPL_OWNER)))
        d.execute(sql.SQL("GRANT CREATE, USAGE ON SCHEMA public TO {}").format(sql.Identifier(lab.role)))


def drop_db(db: str) -> None:
    with _admin() as c:
        c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(db)))


def drop_role(role: str) -> None:
    with _admin() as c:
        c.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def provision(dataset: str, seed: int = VISIBLE_SEED) -> LabDb:
    lab = new_names()
    create_role(lab.role)
    try:
        create_db(lab, dataset, seed)
    except Exception:
        drop_role(lab.role)
        raise
    return lab


def destroy(lab: LabDb) -> None:
    drop_db(lab.db)
    drop_role(lab.role)


def reset(lab: LabDb, dataset: str) -> None:
    drop_db(lab.db)
    create_db(lab, dataset, VISIBLE_SEED)


# ---------------------------------------------------------------- execution ---
def _jsonable(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return v if v == v and abs(v) != float("inf") else str(v)
    if isinstance(v, decimal.Decimal):
        return float(v) if v.is_finite() else str(v)
    if isinstance(v, (dt.date, dt.datetime, dt.time)):
        return v.isoformat()
    if isinstance(v, (bytes, memoryview)):
        return "\\x" + bytes(v).hex()
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    return str(v)


def execute(lab: LabDb, query: str, max_rows: int | None = None) -> dict:
    """Run the player's SQL as the player's role. Returns the last result set, or the real PostgreSQL error."""
    max_rows = max_rows or settings.lab_max_rows
    t0 = time.perf_counter()
    try:
        conn = psycopg.connect(host=settings.lab_host, port=settings.lab_port, dbname=lab.db, user=lab.role,
                               password=role_password(lab.role), autocommit=True, connect_timeout=5,
                               options=f"-c statement_timeout={settings.lab_statement_ms} -c idle_in_transaction_session_timeout=10000",
                               application_name="dm-lab")
    except psycopg.OperationalError:
        return {"ok": False, "error": {"sqlstate": "08001", "message": "No se pudo conectar al laboratorio. Puede haber caducado."},
                "duration_ms": round((time.perf_counter() - t0) * 1000, 1)}
    notices: list[str] = []
    conn.add_notice_handler(lambda d: notices.append(f"{d.severity}: {d.message_primary}"))
    cancelled = threading.Event()

    def _watchdog():
        cancelled.set()
        try:
            conn.cancel_safe()
        except Exception:
            pass

    timer = threading.Timer(settings.lab_watchdog_s, _watchdog)
    timer.start()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(query, prepare=False)  # no params: multiple statements allowed
            last, sets, status_msg, rowcount = None, 0, cur.statusmessage, cur.rowcount
            while True:
                sets += 1
                status_msg, rowcount = cur.statusmessage, cur.rowcount
                if cur.description is not None:
                    rows = cur.fetchmany(max_rows + 1)
                    last = {"columns": [{"name": d.name, "type_oid": d.type_code} for d in cur.description],
                            "rows": [[_jsonable(v) for v in r] for r in rows[:max_rows]], "truncated": len(rows) > max_rows}
                if not cur.nextset():
                    break
        timer.cancel()
        out = {"ok": True, "result": last, "statements": sets, "status": status_msg, "rowcount": rowcount, "notices": notices[:10],
               "duration_ms": round((time.perf_counter() - t0) * 1000, 1)}
        if last is not None:
            size = len(json.dumps(last["rows"], ensure_ascii=False))
            while size > settings.lab_max_bytes and last["rows"]:
                last["rows"] = last["rows"][: len(last["rows"]) // 2]
                last["truncated"] = True
                size = len(json.dumps(last["rows"], ensure_ascii=False))
        return out
    except psycopg.Error as e:
        timer.cancel()
        diag = e.diag
        msg = diag.message_primary or str(e).strip()
        if cancelled.is_set():
            msg = f"La consulta superó el tiempo máximo del laboratorio ({settings.lab_watchdog_s:.0f} s) y fue cancelada."
        return {"ok": False, "duration_ms": round((time.perf_counter() - t0) * 1000, 1), "notices": notices[:10],
                "error": {"sqlstate": diag.sqlstate or getattr(e, "sqlstate", None), "message": msg, "detail": diag.message_detail,
                          "hint": diag.message_hint, "position": int(diag.statement_position) if diag.statement_position else None}}
    finally:
        timer.cancel()
        if not conn.closed:
            conn.close()


def schema(lab: LabDb) -> list[dict]:
    res = execute(lab, """
        SELECT c.relname AS tabla, a.attname AS columna, format_type(a.atttypid, a.atttypmod) AS tipo, a.attnotnull AS not_null,
               EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.oid AND i.indisprimary AND a.attnum = ANY(i.indkey)) AS pk,
               c.reltuples::bigint AS filas_aprox
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
        WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m')
        ORDER BY c.relname, a.attnum""", max_rows=2000)
    if not res["ok"] or not res["result"]:
        return []
    tables: dict[str, dict] = {}
    for tabla, col, tipo, nn, pk, filas in res["result"]["rows"]:
        t = tables.setdefault(tabla, {"name": tabla, "rows": max(int(filas), 0), "columns": []})
        t["columns"].append({"name": col, "type": tipo, "not_null": nn, "pk": pk})
    return list(tables.values())


def run_isolated(dataset: str, seed: int, query: str) -> dict:
    """Run a query in a throwaway copy of a dataset (used for hidden-dataset grading). Always cleaned up."""
    lab = provision(dataset, seed)
    try:
        return execute(lab, query, max_rows=5000)
    finally:
        destroy(lab)
