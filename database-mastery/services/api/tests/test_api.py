"""Integration tests against real PostgreSQL clusters (platform + labs). No mocks."""

import os

import psycopg

from app import content, grading

PLATFORM = os.environ["DM_PLATFORM_DSN"]


# ------------------------------------------------------------------ auth ---
def test_register_login_refresh_rotation(client):
    r = client.post("/v1/auth/register", json={"email": "ana@example.com", "password": "correcto-caballo", "display_name": "Ana"})
    assert r.status_code == 200
    assert client.post("/v1/auth/register", json={"email": "ANA@example.com", "password": "otra-clave-1", "display_name": "X"}).status_code == 409
    assert client.post("/v1/auth/login", json={"email": "ana@example.com", "password": "mala-clave"}).status_code == 401
    tok = client.post("/v1/auth/login", json={"email": "ana@example.com", "password": "correcto-caballo"}).json()
    new = client.post("/v1/auth/refresh", json={"refresh_token": tok["refresh_token"]})
    assert new.status_code == 200
    # Reusing a rotated refresh token revokes the whole family.
    assert client.post("/v1/auth/refresh", json={"refresh_token": tok["refresh_token"]}).status_code == 401
    assert client.post("/v1/auth/refresh", json={"refresh_token": new.json()["refresh_token"]}).status_code == 401


def test_requires_auth(client):
    assert client.get("/v1/me").status_code == 401
    assert client.get("/v1/me", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_guest_upgrade(client, auth):
    assert client.post("/v1/auth/upgrade", json={"email": "guest@example.com", "password": "una-clave-larga"}, headers=auth).status_code == 200
    assert client.post("/v1/auth/login", json={"email": "guest@example.com", "password": "una-clave-larga"}).status_code == 200


# ------------------------------------------------------------------ labs ---
def test_lab_runs_real_postgres(client, auth):
    lab = client.post("/v1/labs", json={"dataset": "retail"}, headers=auth).json()
    r = client.post(f"/v1/labs/{lab['id']}/execute", json={"sql": "SELECT count(*) AS n, version() AS v FROM clientes"}, headers=auth).json()
    assert r["ok"] and r["result"]["columns"][0]["name"] == "n"
    assert r["result"]["rows"][0][0] >= 42 and "PostgreSQL" in r["result"]["rows"][0][1]
    # Multi-statement scripts, DDL and DML work; last result set is returned.
    r = client.post(f"/v1/labs/{lab['id']}/execute", headers=auth, json={"sql":
        "CREATE TABLE notas(id int primary key, t text); INSERT INTO notas VALUES (1,'hola'); CREATE INDEX ON clientes(ciudad); SELECT * FROM notas"}).json()
    assert r["ok"] and r["result"]["rows"] == [[1, "hola"]] and r["statements"] == 4
    # Real errors come back with SQLSTATE and coaching.
    r = client.post(f"/v1/labs/{lab['id']}/execute", json={"sql": "SELECT nombre FROM clientes WHERE ciudad = Madrid"}, headers=auth).json()
    assert not r["ok"] and r["error"]["sqlstate"] == "42703" and r["coach"]["code"] == "unquoted_text"
    # Reset restores the template.
    assert client.post(f"/v1/labs/{lab['id']}/reset", headers=auth).status_code == 200
    r = client.post(f"/v1/labs/{lab['id']}/execute", json={"sql": "SELECT * FROM notas"}, headers=auth).json()
    assert r["error"]["sqlstate"] == "42P01"
    schema = client.get(f"/v1/labs/{lab['id']}/schema", headers=auth).json()["tables"]
    assert {t["name"] for t in schema} == {"clientes", "productos", "pedidos"}


def test_lab_isolation(client, auth, auth2):
    a = client.post("/v1/labs", json={"dataset": "retail"}, headers=auth).json()
    b = client.post("/v1/labs", json={"dataset": "retail"}, headers=auth2).json()
    # Another player cannot use my lab id.
    assert client.post(f"/v1/labs/{a['id']}/execute", json={"sql": "SELECT 1"}, headers=auth2).status_code == 404
    with psycopg.connect(PLATFORM) as c:
        other_db = c.execute("SELECT db_name FROM lab_sessions WHERE id=%s", (b["id"],)).fetchone()[0]
    attacks = {
        "connect_other": f"SELECT * FROM dblink('dbname={other_db}', 'select 1') AS t(x int)",
        "read_file": "SELECT pg_read_file('/etc/passwd')",
        "copy_program": "COPY clientes TO PROGRAM 'id'",
        "copy_file": "COPY clientes TO '/tmp/x.csv'",
        "superuser": "ALTER ROLE CURRENT_USER SUPERUSER",
        "create_db": "CREATE DATABASE hack",
        "create_role": "CREATE ROLE hacker",
        "untrusted_lang": "CREATE FUNCTION f() RETURNS int LANGUAGE plpython3u AS 'return 1'",
        "set_role": "SET ROLE labadmin",
    }
    for name, q in attacks.items():
        r = client.post(f"/v1/labs/{a['id']}/execute", json={"sql": q}, headers=auth).json()
        assert not r["ok"], f"{name} should fail: {r}"
    # A direct connection with my role to someone else's database is refused.
    from app import labs
    with psycopg.connect(PLATFORM) as c:
        my_role = c.execute("SELECT role_name FROM lab_sessions WHERE id=%s", (a["id"],)).fetchone()[0]
    try:
        psycopg.connect(host="127.0.0.1", port=54322, dbname=other_db, user=my_role, password=labs.role_password(my_role)).close()
        raise AssertionError("cross-database connection should be refused")
    except psycopg.OperationalError as e:
        assert "permission denied" in str(e)


def test_lab_watchdog_cancels_even_if_timeout_disabled(client, auth):
    lab = client.post("/v1/labs", json={"dataset": "retail"}, headers=auth).json()
    r = client.post(f"/v1/labs/{lab['id']}/execute", json={"sql": "SET statement_timeout = 0; SELECT pg_sleep(30)"}, headers=auth).json()
    assert not r["ok"] and r["error"]["sqlstate"] == "57014" and r["duration_ms"] < 9000


def test_result_row_cap(client, auth):
    lab = client.post("/v1/labs", json={"dataset": "retail"}, headers=auth).json()
    r = client.post(f"/v1/labs/{lab['id']}/execute", json={"sql": "SELECT g FROM generate_series(1, 5000) g"}, headers=auth).json()
    assert r["ok"] and len(r["result"]["rows"]) == 500 and r["result"]["truncated"]


# --------------------------------------------------------------- grading ---
def test_grading_hidden_datasets_and_coaching():
    v = {"ciudad": "Madrid", "umbral": 500}
    ref = content.mission_reference(v)
    assert grading.grade_query("retail", ref, ref, 2, context=v)["passed"]
    # Hard-coding the visible answer does not pass the hidden datasets.
    from app import labs
    vis = labs.run_isolated("retail", 1, ref)["result"]["rows"]
    hard = "SELECT * FROM (VALUES " + ", ".join(f"('{n}', '{e}', {g})" for n, e, g in vis) + ") t(nombre, email, gasto_total)"
    g = grading.grade_query("retail", hard, ref, 2, context=v)
    assert not g["passed"] and g["checks"][0]["ok"] and not g["checks"][1]["ok"]
    g = grading.grade_query("retail", "SELECT nombre, email, gasto_total FROM clientes WHERE gasto_total > 500 ORDER BY gasto_total DESC", ref, 2, context=v)
    assert not g["passed"] and g["coach"]["code"] == "too_many"
    g = grading.grade_query("retail", ref.replace("DESC", "ASC"), ref, 2, context=v)
    assert g["coach"]["code"] == "order_dir"
    g = grading.grade_query("retail", ref.replace(" > 500", " > 900"), ref, 2, context=v)
    assert g["coach"]["code"] == "too_few"
    g = grading.grade_query("retail", "SELECT nombre FROM clientes", ref, 2, context=v)
    assert g["coach"]["code"] == "columns"
    # Destructive player SQL only affects a throwaway copy.
    g = grading.grade_query("retail", "DELETE FROM pedidos; " + ref, ref, 2, context=v)
    assert g["passed"]


# --------------------------------------------------------- lesson + map ---
def test_lesson_flow_and_unlock(client, auth):
    m = client.get("/v1/map", headers=auth).json()
    city = next(t for t in m["territories"] if t["id"] == "sql-city")
    states = {n["id"]: n["state"] for n in city["nodes"]}
    assert states["sql-l1"] == "available" and states["sql-m1"] == "locked"
    lesson = client.get("/v1/lessons/sql-l1", headers=auth).json()
    assert all("answer" not in s and "reference" not in s for s in lesson["steps"])
    assert client.post("/v1/lessons/sql-l1/complete", headers=auth).status_code == 409
    chk = lambda step, ans: client.post("/v1/lessons/sql-l1/check", json={"step_id": step, "answer": ans}, headers=auth).json()
    assert chk("col", "nombre")["correct"] is False
    assert chk("col", "ciudad")["correct"] is True
    assert chk("row", "3")["correct"] is True
    assert chk("pk", "nombre")["text"].startswith("Dos clientes")
    assert chk("pk", "id")["correct"] is True
    assert chk("build", {"columns": ["nombre", "ciudad"], "value": "Sevilla"})["correct"] is False
    assert chk("build", {"columns": ["nombre"], "value": "Sevilla"})["correct"] is True
    bad = chk("write", "SELECT nombre FROM clientes WHERE ciudad = Bilbao")
    assert bad["correct"] is False and "rodeas" in bad["text"]
    assert chk("write", "SELECT nombre FROM clientes WHERE ciudad = 'Bilbao';")["correct"] is True
    done = client.post("/v1/lessons/sql-l1/complete", headers=auth).json()
    assert done["xp"] == 120 and done["achievements"][0]["code"] == "first_lesson"
    m = client.get("/v1/map", headers=auth).json()
    city = next(t for t in m["territories"] if t["id"] == "sql-city")
    states = {n["id"]: n["state"] for n in city["nodes"]}
    assert states["sql-l1"] == "completed" and states["sql-m1"] == "available" and states["sql-l2"] == "locked"


def _finish_lesson(client, auth):
    for step, ans in [("col", "ciudad"), ("row", "3"), ("pk", "id"), ("build", {"columns": ["nombre"], "value": "Sevilla"}),
                      ("write", "SELECT nombre FROM clientes WHERE ciudad = 'Bilbao'")]:
        client.post("/v1/lessons/sql-l1/check", json={"step_id": step, "answer": ans}, headers=auth)
    client.post("/v1/lessons/sql-l1/complete", headers=auth)


def test_mission_locked_then_full_flow(client, auth):
    assert client.post("/v1/missions/sql-m1/start", headers=auth).status_code == 403
    _finish_lesson(client, auth)
    s = client.post("/v1/missions/sql-m1/start", headers=auth).json()
    assert "reference" not in str(s) and s["brief"]["objectives"]
    aid, lab = s["attempt_id"], s["lab"]["id"]
    assert client.post(f"/v1/missions/attempts/{aid}/meeting", json={"choice": "ask"}, headers=auth).json()["expression"] == "happy"
    client.post(f"/v1/labs/{lab}/execute", json={"sql": "SELECT * FROM clientes LIMIT 5"}, headers=auth)
    h = client.post(f"/v1/missions/attempts/{aid}/hint", headers=auth).json()
    assert h["level"] == 1 and "SELECT" in h["text"]
    with psycopg.connect(PLATFORM) as c:
        variant = c.execute("SELECT variant FROM mission_attempts WHERE id=%s", (aid,)).fetchone()[0]
    wrong = client.post(f"/v1/missions/attempts/{aid}/submit", headers=auth,
                        json={"sql": f"SELECT nombre, email, gasto_total FROM clientes WHERE ciudad = '{variant['ciudad']}'"}).json()
    assert wrong["passed"] is False and wrong["coach"]["text"]
    ok = client.post(f"/v1/missions/attempts/{aid}/submit", headers=auth, json={"sql": content.mission_reference(variant)}).json()
    assert ok["passed"] and ok["grade"] in {"A+", "A", "B", "C", "D"} and ok["xp"] > 0
    assert {a["code"] for a in ok["achievements"]} >= {"first_mission", "debugger", "careful"}
    assert client.post(f"/v1/missions/attempts/{aid}/submit", headers=auth, json={"sql": "SELECT 1"}).status_code == 409
    # Replay gets a different variant.
    s2 = client.post("/v1/missions/sql-m1/start", headers=auth).json()
    with psycopg.connect(PLATFORM) as c:
        v2 = c.execute("SELECT variant FROM mission_attempts WHERE id=%s", (s2["attempt_id"],)).fetchone()[0]
    assert v2 != variant
    me = client.get("/v1/me", headers=auth).json()
    assert me["xp"] > 120 and me["stats"]["missions_passed"] == 1 and me["next"]["node_id"] == "sql-m1"


def test_reaper_and_account_deletion(client):
    from app.main import reap_labs
    h = {"Authorization": "Bearer " + client.post("/v1/auth/guest", json={"display_name": "Temp"}).json()["access_token"]}
    lab = client.post("/v1/labs", json={"dataset": "retail"}, headers=h).json()
    assert reap_labs(idle_minutes=0) >= 1
    assert client.post(f"/v1/labs/{lab['id']}/execute", json={"sql": "SELECT 1"}, headers=h).status_code == 404
    client.post("/v1/labs", json={"dataset": "retail"}, headers=h)
    assert client.delete("/v1/me", headers=h).status_code == 200
    assert client.get("/v1/me", headers=h).status_code == 401
