"""Stage 2 (SQL City lessons 2-5 and exam) against real PostgreSQL. No mocks."""

import os
import random

import psycopg

from app import city, content, grading, labs

PLATFORM = os.environ["DM_PLATFORM_DSN"]
SEEDS = (content.VISIBLE_SEED, *content.HIDDEN_SEEDS)


def _rows(seed: int, sql: str) -> list:
    lab = labs.provision("retail", seed)
    try:
        r = labs.execute(lab, sql, max_rows=5000)
    finally:
        labs.destroy(lab)
    assert r["ok"], r
    return (r["result"] or {}).get("rows", [])


# --------------------------------------------------------- content sanity ---
def test_dataset_has_unknown_phones_in_every_city():
    for seed in SEEDS:
        rows = _rows(seed, "SELECT ciudad, count(*) FILTER (WHERE telefono IS NULL), count(telefono) FROM clientes GROUP BY ciudad")
        assert len(rows) == 6
        assert sum(r[1] for r in rows) > 3 and all(r[2] > 0 for r in rows)


def test_every_lesson_reference_is_meaningful_on_every_dataset():
    """A result reference must return rows on every dataset; a state reference must change the checked state."""
    for (lesson, step), key in content.LESSON_KEYS.items():
        if "reference" not in key:
            continue
        for seed in SEEDS:
            if key.get("mode") == "state":
                lab = labs.provision("retail", seed)
                try:
                    before = labs.execute(lab, key["check"], max_rows=5000)["result"]["rows"]
                    assert labs.execute(lab, key["reference"])["ok"]
                    after = labs.execute(lab, key["check"], max_rows=5000)["result"]["rows"]
                finally:
                    labs.destroy(lab)
                assert before != after, (lesson, step, seed)
            else:
                assert _rows(seed, key["reference"]), (lesson, step, seed)


def test_exam_variants_are_meaningful_on_every_dataset():
    for task in content.EXAM["tasks"]:
        for v in {repr(city.exam_variant(random.Random(i))[task["id"]]): city.exam_variant(random.Random(i))[task["id"]]
                  for i in range(40)}.values():
            key = city.exam_key(task, v)
            for seed in SEEDS:
                if key["mode"] == "state":
                    lab = labs.provision("retail", seed)
                    try:
                        before = labs.execute(lab, key["check"], max_rows=5000)["result"]["rows"]
                        assert labs.execute(lab, key["reference"])["ok"]
                        assert before != labs.execute(lab, key["check"], max_rows=5000)["result"]["rows"], (task["id"], v, seed)
                    finally:
                        labs.destroy(lab)
                elif task["id"] != "t2":  # a count of 0 is a valid answer
                    assert _rows(seed, key["reference"]), (task["id"], v, seed)


# ---------------------------------------------------------------- grading ---
def test_state_grading_and_tips():
    upd = content.LESSON_KEYS[("sql-l5", "write_update")]
    assert grading.grade("retail", "UPDATE productos SET precio = 49.9 WHERE id = 4", upd)["passed"]
    g = grading.grade("retail", "UPDATE productos SET precio = 49.90", upd)
    assert not g["passed"] and g["coach"]["code"] == "tip" and "WHERE" in g["coach"]["text"]
    dele = content.LESSON_KEYS[("sql-l5", "write_delete")]
    sql = "DELETE FROM pedidos WHERE cantidad = 1 AND fecha < '2026-02-01'"
    g = grading.grade("retail", sql, dele)
    assert not g["passed"] and g["coach"]["code"] == "procedure"  # right state, but no transaction
    assert grading.grade("retail", f"BEGIN; {sql}; COMMIT;", dele)["passed"]
    ins = content.LESSON_KEYS[("sql-l5", "write_insert")]
    g = grading.grade("retail", "INSERT INTO clientes VALUES (1, 'X', 'Madrid', 'x@x.test', 0, '2026-12-01')", ins)
    assert not g["passed"] and g["coach"]["code"] == "unique"


def test_result_tips_and_order_on_dates():
    w_or = content.LESSON_KEYS[("sql-l2", "write_or")]
    g = grading.grade("retail", "SELECT nombre, ciudad FROM clientes WHERE ciudad = 'Bilbao' OR ciudad = 'Málaga' AND gasto_total >= 1000", w_or)
    assert not g["passed"] and g["coach"]["code"] == "tip" and "paréntesis" in g["coach"]["text"]
    assert grading.grade("retail", "SELECT nombre, ciudad FROM clientes WHERE (ciudad = 'Bilbao' OR ciudad = 'Málaga') AND gasto_total >= 1000", w_or)["passed"]
    w_null = content.LESSON_KEYS[("sql-l2", "write_null")]
    g = grading.grade("retail", "SELECT nombre, telefono FROM clientes WHERE ciudad = 'Valencia' AND telefono != NULL", w_null)
    assert not g["passed"] and "NULL" in g["coach"]["text"]
    having = content.LESSON_KEYS[("sql-l3", "write_having")]
    g = grading.grade("retail", "SELECT ciudad, count(*) FROM clientes WHERE count(*) > 8 GROUP BY ciudad", having)
    assert not g["passed"] and "HAVING" not in g["coach"]["text"] and "grupos" in g["coach"]["text"]
    t4 = next(t for t in content.EXAM["tasks"] if t["id"] == "t4")
    key = city.exam_key(t4, {"pid": 2})
    asc = key["reference"].replace("DESC", "ASC")
    g = grading.grade("retail", asc, key)  # dates in the wrong direction: no crash, flagged as reversed order
    assert not g["passed"] and g["coach"]["code"] == "order_dir"


# ------------------------------------------------------------- API flows ---
def _complete_lesson(client, auth, lesson_id):
    for (lid, step), key in content.LESSON_KEYS.items():
        if lid != lesson_id:
            continue
        if "answer" in key:
            answer = key["answer"]
        elif "reference" in key:
            answer = key["reference"]
            if key.get("require"):
                answer = f"BEGIN; {answer}; COMMIT;"
        else:
            answer = {"columns": ["nombre"], "value": "Sevilla"}
        r = client.post(f"/v1/lessons/{lid}/check", json={"step_id": step, "answer": answer}, headers=auth).json()
        assert r["correct"], (lid, step, r)
    r = client.post(f"/v1/lessons/{lesson_id}/complete", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def test_link_step_feedback(client, auth):
    r = client.post("/v1/lessons/sql-l4/check", json={"step_id": "link", "answer": "producto_id->id"}, headers=auth).json()
    assert not r["correct"] and "productos" in r["text"]


def test_city_path_exam_and_rank(client, auth):
    # The exam is locked until lesson 5 is done.
    assert client.post("/v1/exams/sql-exam/start", headers=auth).status_code == 403
    for lid in ("sql-l1", "sql-l2", "sql-l3", "sql-l4", "sql-l5"):
        out = _complete_lesson(client, auth, lid)
    assert any(a["code"] == "city_lessons" for a in out["achievements"])
    nodes = {n["id"]: n for t in client.get("/v1/map", headers=auth).json()["territories"] for n in t["nodes"]}
    assert nodes["sql-exam"]["state"] == "available"

    # A failed attempt: unlocked, but not passed, rank unchanged.
    s = client.post("/v1/exams/sql-exam/start", headers=auth).json()
    assert len(s["tasks"]) == 6 and "{" not in "".join(t["text"] for t in s["tasks"])
    r = client.post(f"/v1/exams/attempts/{s['attempt_id']}/answer", json={"task_id": "t1", "sql": "SELECT 1"}, headers=auth).json()
    assert r["correct"] is False and "coach" not in r  # no coaching during an exam
    f = client.post(f"/v1/exams/attempts/{s['attempt_id']}/finish", headers=auth).json()
    assert not f["passed"] and f["correct"] == 0 and not f["rank_up"]
    assert client.post(f"/v1/exams/attempts/{s['attempt_id']}/finish", headers=auth).status_code == 409

    # Passing attempts with the real reference answers until every examined competency is mastered.
    with psycopg.connect(PLATFORM) as c:
        uid = c.execute("SELECT user_id FROM exam_attempts WHERE id=%s", (s["attempt_id"],)).fetchone()[0]
    rank_up = False
    for _ in range(4):
        s = client.post("/v1/exams/sql-exam/start", headers=auth).json()
        with psycopg.connect(PLATFORM) as c:
            variant = c.execute("SELECT variant FROM exam_attempts WHERE id=%s", (s["attempt_id"],)).fetchone()[0]
        for t in content.EXAM["tasks"]:
            sql = city.exam_key(t, variant[t["id"]])["reference"]
            r = client.post(f"/v1/exams/attempts/{s['attempt_id']}/answer", json={"task_id": t["id"], "sql": sql}, headers=auth).json()
            assert r["correct"], (t["id"], r)
        f = client.post(f"/v1/exams/attempts/{s['attempt_id']}/finish", headers=auth).json()
        assert f["passed"] and f["correct"] == 6 and f["xp"] > 0
        if f["rank_up"]:
            rank_up = True
            assert f["rank"] == "Junior SQL Developer" and any(a["code"] == "rank_junior" for a in f["achievements"])
            break
        assert "90 %" in f["coach"]["text"]
    assert rank_up
    me = client.get("/v1/me", headers=auth).json()
    assert me["rank"]["index"] == 1 and me["rank"]["title"] == "Junior SQL Developer"
    with psycopg.connect(PLATFORM) as c:
        assert c.execute("SELECT count(*) FROM exam_attempts WHERE user_id=%s AND passed", (uid,)).fetchone()[0] >= 1


def test_exam_time_limit(client, auth):
    for lid in ("sql-l1", "sql-l2", "sql-l3", "sql-l4", "sql-l5"):
        _complete_lesson(client, auth, lid)
    s = client.post("/v1/exams/sql-exam/start", headers=auth).json()
    with psycopg.connect(PLATFORM) as c:
        c.execute("UPDATE exam_attempts SET started_at = now() - interval '20 minutes' WHERE id=%s", (s["attempt_id"],))
    r = client.post(f"/v1/exams/attempts/{s['attempt_id']}/answer", json={"task_id": "t1", "sql": "SELECT 1"}, headers=auth)
    assert r.status_code == 409 and r.json()["detail"] == "time_over"
