"""DATABASE MASTERY API (MVP stage 1)."""

from __future__ import annotations

import logging
import random
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, EmailStr, Field, field_validator

from . import city, content, grading, labs, progress
from .config import settings
from .db import close_pool, init_pool, migrate, tx
from .security import current_user, hash_password, issue_tokens, rotate_refresh, verify_password

log = logging.getLogger("dm")


# ------------------------------------------------------------------ lifecycle ---
def reap_labs(idle_minutes: int | None = None) -> int:
    """Destroy lab sessions idle for too long. Safe to run repeatedly."""
    mins = settings.lab_idle_minutes if idle_minutes is None else idle_minutes
    with tx() as c:
        rows = c.execute("SELECT id, db_name, role_name FROM lab_sessions WHERE ended_at IS NULL AND last_used_at < now() - make_interval(mins => %s)",
                         (mins,)).fetchall()
    for r in rows:
        try:
            labs.destroy(labs.LabDb(r["db_name"], r["role_name"]))
            with tx() as c:
                c.execute("UPDATE lab_sessions SET ended_at=now() WHERE id=%s", (r["id"],))
        except Exception:  # keep going; next run retries
            log.exception("reaper failed for %s", r["id"])
    return len(rows)


_stop = threading.Event()


def _reaper_loop():
    while not _stop.wait(300):
        try:
            reap_labs()
        except Exception:
            log.exception("reaper loop")


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate(settings.platform_dsn)
    init_pool(settings.platform_dsn)
    labs.bootstrap()
    t = threading.Thread(target=_reaper_loop, daemon=True)
    t.start()
    yield
    _stop.set()
    close_pool()


app = FastAPI(title="DATABASE MASTERY API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST", "DELETE"],
                   allow_headers=["Authorization", "Content-Type"])


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "internal_error"}, status_code=500)


# ------------------------------------------------------------------ rate limit ---
_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()


def rate_limit(key: str, per_minute: int) -> None:
    """In-memory sliding window (single process). Replaced by Redis in stage 3 — see GAME_DESIGN_2 §11."""
    now = time.monotonic()
    with _hits_lock:
        q = _hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= per_minute:
            raise HTTPException(429, "rate_limited")
        q.append(now)


# -------------------------------------------------------------------- schemas ---
class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=40)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class Guest(BaseModel):
    display_name: str = Field(min_length=1, max_length=40)

    @field_validator("display_name")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("empty")
        return v


class Refresh(BaseModel):
    refresh_token: str = Field(max_length=200)


class Upgrade(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class SqlIn(BaseModel):
    sql: str = Field(min_length=1, max_length=10_000)


class LabCreate(BaseModel):
    dataset: str = Field(pattern=r"^[a-z]+$")


class LessonCheck(BaseModel):
    step_id: str = Field(max_length=40)
    answer: str | dict = Field(...)


class MeetingIn(BaseModel):
    choice: str = Field(max_length=20)


# ----------------------------------------------------------------------- auth ---
@app.get("/health")
def health():
    return {"ok": True}


@app.post("/v1/auth/register")
def register(body: Register, request: Request):
    rate_limit(f"auth:{request.client.host if request.client else '?'}", 20)
    uid = uuid.uuid4()
    with tx() as c:
        if c.execute("SELECT 1 FROM users WHERE email=%s", (body.email.lower(),)).fetchone():
            raise HTTPException(409, "email_taken")
        c.execute("INSERT INTO users(id,email,password_hash,display_name) VALUES (%s,%s,%s,%s)",
                  (uid, body.email.lower(), hash_password(body.password), body.display_name.strip()))
    return issue_tokens(uid)


@app.post("/v1/auth/login")
def login(body: Login, request: Request):
    rate_limit(f"auth:{request.client.host if request.client else '?'}", 20)
    with tx() as c:
        u = c.execute("SELECT id, password_hash FROM users WHERE email=%s", (body.email.lower(),)).fetchone()
    if not u or not verify_password(body.password, u["password_hash"]):
        raise HTTPException(401, "invalid_credentials")
    return issue_tokens(u["id"])


@app.post("/v1/auth/guest")
def guest(body: Guest, request: Request):
    rate_limit(f"auth:{request.client.host if request.client else '?'}", 20)
    uid = uuid.uuid4()
    with tx() as c:
        c.execute("INSERT INTO users(id,display_name,is_guest) VALUES (%s,%s,true)", (uid, body.display_name))
    return issue_tokens(uid)


@app.post("/v1/auth/refresh")
def refresh(body: Refresh):
    return rotate_refresh(body.refresh_token)


@app.post("/v1/auth/upgrade")
def upgrade(body: Upgrade, user=Depends(current_user)):
    if not user["is_guest"]:
        raise HTTPException(400, "not_guest")
    with tx() as c:
        if c.execute("SELECT 1 FROM users WHERE email=%s", (body.email.lower(),)).fetchone():
            raise HTTPException(409, "email_taken")
        c.execute("UPDATE users SET email=%s, password_hash=%s, is_guest=false WHERE id=%s",
                  (body.email.lower(), hash_password(body.password), user["id"]))
    return {"ok": True}


@app.delete("/v1/me")
def delete_me(user=Depends(current_user)):
    """Account deletion (App Store 5.1.1(v)): destroys labs and all personal data."""
    with tx() as c:
        rows = c.execute("SELECT db_name, role_name FROM lab_sessions WHERE user_id=%s AND ended_at IS NULL", (user["id"],)).fetchall()
    for r in rows:
        labs.destroy(labs.LabDb(r["db_name"], r["role_name"]))
    with tx() as c:
        c.execute("DELETE FROM users WHERE id=%s", (user["id"],))
    return {"ok": True}


# -------------------------------------------------------------------- profile ---
@app.get("/v1/me")
def me(user=Depends(current_user)):
    with tx() as c:
        return progress.profile(c, user)


@app.post("/v1/me/onboarded")
def onboarded(user=Depends(current_user)):
    with tx() as c:
        c.execute("UPDATE users SET onboarded=true WHERE id=%s", (user["id"],))
    return {"ok": True}


@app.get("/v1/map")
def game_map(user=Depends(current_user)):
    with tx() as c:
        return {"territories": progress.game_map(c, user["id"]), "threshold": content.MASTERY_THRESHOLD}


# ----------------------------------------------------------------------- labs ---
def _owned_lab(c, lab_id: str, user) -> dict:
    try:
        uuid.UUID(lab_id)
    except ValueError:
        raise HTTPException(404, "lab_not_found")
    row = c.execute("SELECT * FROM lab_sessions WHERE id=%s AND user_id=%s AND ended_at IS NULL", (lab_id, user["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "lab_not_found")
    return row


def _open_lab(user_id, dataset: str) -> dict:
    with tx() as c:
        n = c.execute("SELECT COUNT(*) AS n FROM lab_sessions WHERE user_id=%s AND ended_at IS NULL", (user_id,)).fetchone()["n"]
        old = c.execute("SELECT id, db_name, role_name FROM lab_sessions WHERE user_id=%s AND ended_at IS NULL ORDER BY last_used_at",
                        (user_id,)).fetchall()
    for r in old[: max(0, n - 2)]:  # quota: at most 3 open labs per player; the oldest are recycled
        labs.destroy(labs.LabDb(r["db_name"], r["role_name"]))
        with tx() as c:
            c.execute("UPDATE lab_sessions SET ended_at=now() WHERE id=%s", (r["id"],))
    t0 = time.perf_counter()
    lab = labs.provision(dataset)
    lid = uuid.uuid4()
    with tx() as c:
        c.execute("INSERT INTO lab_sessions(id,user_id,dataset,db_name,role_name) VALUES (%s,%s,%s,%s,%s)",
                  (lid, user_id, dataset, lab.db, lab.role))
    return {"id": str(lid), "dataset": dataset, "engine": "PostgreSQL", "provision_ms": round((time.perf_counter() - t0) * 1000)}


@app.post("/v1/labs")
def create_lab(body: LabCreate, user=Depends(current_user)):
    if body.dataset not in content.DATASETS:
        raise HTTPException(404, "dataset_not_found")
    rate_limit(f"labcreate:{user['id']}", 10)
    return _open_lab(user["id"], body.dataset)


@app.get("/v1/labs/{lab_id}/schema")
def lab_schema(lab_id: str, user=Depends(current_user)):
    with tx() as c:
        row = _owned_lab(c, lab_id, user)
    return {"tables": labs.schema(labs.LabDb(row["db_name"], row["role_name"]))}


@app.post("/v1/labs/{lab_id}/execute")
def lab_execute(lab_id: str, body: SqlIn, user=Depends(current_user)):
    rate_limit(f"exec:{user['id']}", settings.lab_rate_per_minute)
    with tx() as c:
        row = _owned_lab(c, lab_id, user)
        c.execute("UPDATE lab_sessions SET last_used_at=now() WHERE id=%s", (row["id"],))
    res = labs.execute(labs.LabDb(row["db_name"], row["role_name"]), body.sql)
    with tx() as c:
        att = c.execute("SELECT id FROM mission_attempts WHERE lab_session_id=%s AND finished_at IS NULL ORDER BY started_at DESC LIMIT 1",
                        (row["id"],)).fetchone()
        if att:
            explored = bool(res["ok"] and res.get("result") and "*" in body.sql)
            c.execute("UPDATE mission_attempts SET runs=runs+1, errors=errors+%s, explored=explored OR %s WHERE id=%s",
                      (0 if res["ok"] else 1, explored, att["id"]))
        if res["ok"] and progress.unlock(c, user["id"], "first_query"):
            res["achievement"] = {"code": "first_query", "title": content.ACHIEVEMENTS["first_query"][0]}
    if not res["ok"]:
        res["coach"] = grading.coach_error(res["error"], body.sql)
    res["engine"] = "PostgreSQL"
    return res


@app.post("/v1/labs/{lab_id}/reset")
def lab_reset(lab_id: str, user=Depends(current_user)):
    rate_limit(f"labcreate:{user['id']}", 10)
    with tx() as c:
        row = _owned_lab(c, lab_id, user)
    labs.reset(labs.LabDb(row["db_name"], row["role_name"]), row["dataset"])
    return {"ok": True}


@app.delete("/v1/labs/{lab_id}")
def lab_delete(lab_id: str, user=Depends(current_user)):
    with tx() as c:
        row = _owned_lab(c, lab_id, user)
    labs.destroy(labs.LabDb(row["db_name"], row["role_name"]))
    with tx() as c:
        c.execute("UPDATE lab_sessions SET ended_at=now() WHERE id=%s", (row["id"],))
    return {"ok": True}


# -------------------------------------------------------------------- lessons ---
def _public_step(s: dict) -> dict:
    return {k: v for k, v in s.items()}  # lesson steps hold no answers; keys live in LESSON_KEYS


@app.get("/v1/lessons/{lesson_id}")
def get_lesson(lesson_id: str, user=Depends(current_user)):
    lesson = content.LESSONS.get(lesson_id)
    if not lesson:
        raise HTTPException(404, "lesson_not_found")
    return {"id": lesson["id"], "title": lesson["title"], "dataset": lesson["dataset"],
            "steps": [_public_step(s) for s in lesson["steps"]]}


@app.post("/v1/lessons/{lesson_id}/check")
def check_lesson(lesson_id: str, body: LessonCheck, user=Depends(current_user)):
    key = content.LESSON_KEYS.get((lesson_id, body.step_id))
    if key is None:
        raise HTTPException(404, "step_not_found")
    rate_limit(f"check:{user['id']}", 30)
    step = next(s for s in content.LESSONS[lesson_id]["steps"] if s["id"] == body.step_id)
    out: dict
    if step["type"] in ("tap_column", "tap_row", "choice", "link"):
        ans = str(body.answer)
        ok = ans == key["answer"]
        fb = key.get("right", "¡Exacto!") if ok else key.get("feedback", {}).get(ans, key.get("wrong", "No es esa. Vuelve a mirar con calma."))
        out = {"correct": ok, "expression": "happy" if ok else "thinking", "text": fb}
    elif step["type"] == "builder":
        a = body.answer if isinstance(body.answer, dict) else {}
        cols = [c for c in a.get("columns", []) if c in step["columns"]]
        ok = cols == ["nombre"] and a.get("value") == "Sevilla"
        if ok:
            text = "¡Perfecto! El motor ha recorrido todas las filas y se ha quedado solo con las de Sevilla."
        elif a.get("value") != "Sevilla":
            text = "Mira la condición: ¿qué ciudad pide el reto?"
        elif "nombre" not in cols:
            text = "Necesitas la columna con el nombre del cliente."
        else:
            text = "Casi: el reto pide solo los nombres. Quita las columnas que sobran."
        out = {"correct": ok, "expression": "happy" if ok else "thinking", "text": text}
    elif step["type"] == "sql":
        if not isinstance(body.answer, str) or len(body.answer) > settings.lab_max_sql:
            raise HTTPException(422, "invalid_answer")
        g = grading.grade(key["dataset"], body.answer, key)
        ok = g["passed"]
        coach = g["coach"] or {"expression": "happy", "text": "¡Correcto! Lo he comprobado en PostgreSQL y en dos bases de datos ocultas con otros datos."}
        out = {"correct": ok, "expression": coach["expression"], "text": coach["text"], "checks": [{k: c[k] for k in ("dataset", "ok")} for c in g["checks"]]}
    else:
        raise HTTPException(400, "not_checkable")
    with tx() as c:
        prev = c.execute("SELECT tries, correct FROM lesson_answers WHERE user_id=%s AND lesson_id=%s AND step_id=%s",
                         (user["id"], lesson_id, body.step_id)).fetchone()
        tries = (prev["tries"] if prev else 0) + 1
        c.execute("""INSERT INTO lesson_answers(user_id, lesson_id, step_id, tries, correct) VALUES (%s,%s,%s,%s,%s)
                     ON CONFLICT (user_id, lesson_id, step_id) DO UPDATE SET tries=EXCLUDED.tries, correct=lesson_answers.correct OR EXCLUDED.correct""",
                  (user["id"], lesson_id, body.step_id, tries, ok))
        if not (prev and prev["correct"]):
            # Guided lesson evidence counts half; first-try success counts more than a later one.
            progress.add_evidence(c, user["id"], key["competencies"], ok, 0.5 if tries == 1 else 0.3)
    return out


@app.post("/v1/lessons/{lesson_id}/complete")
def complete_lesson(lesson_id: str, user=Depends(current_user)):
    lesson = content.LESSONS.get(lesson_id)
    if not lesson:
        raise HTTPException(404, "lesson_not_found")
    needed = [s for (lid, s) in content.LESSON_KEYS if lid == lesson_id]
    with tx() as c:
        ok = {r["step_id"] for r in c.execute("SELECT step_id FROM lesson_answers WHERE user_id=%s AND lesson_id=%s AND correct",
                                              (user["id"], lesson_id))}
        missing = [s for s in needed if s not in ok]
        if missing:
            raise HTTPException(409, {"code": "steps_pending", "steps": missing})
        first = c.execute("""INSERT INTO node_progress(user_id,node_id,completed_at,plays) VALUES (%s,%s,now(),1)
                             ON CONFLICT (user_id,node_id) DO UPDATE SET plays=node_progress.plays+1 RETURNING (xmax = 0) AS inserted""",
                          (user["id"], lesson_id)).fetchone()["inserted"]
        xp = 120 if first else 20
        progress.add_xp(c, user["id"], xp, f"lesson:{lesson_id}")
        new = ["first_lesson"] if progress.unlock(c, user["id"], "first_lesson") else []
        done = {r["node_id"] for r in c.execute("SELECT node_id FROM node_progress WHERE user_id=%s AND completed_at IS NOT NULL", (user["id"],))}
        if all(l in done for l in content.LESSONS) and progress.unlock(c, user["id"], "city_lessons"):
            new.append("city_lessons")
    return {"xp": xp, "achievements": [{"code": a, "title": content.ACHIEVEMENTS[a][0]} for a in new]}


# ------------------------------------------------------------------- missions ---
def _attempt(c, attempt_id: str, user) -> dict:
    try:
        uuid.UUID(attempt_id)
    except ValueError:
        raise HTTPException(404, "attempt_not_found")
    a = c.execute("SELECT * FROM mission_attempts WHERE id=%s AND user_id=%s", (attempt_id, user["id"])).fetchone()
    if a is None:
        raise HTTPException(404, "attempt_not_found")
    return a


@app.post("/v1/missions/{mission_id}/start")
def start_mission(mission_id: str, user=Depends(current_user)):
    if mission_id != content.MISSION_1["id"]:
        raise HTTPException(404, "mission_not_found")
    with tx() as c:
        st = progress.node_state(content.NODES[mission_id], progress._completed(c, user["id"]), progress._mastery(c, user["id"]))
        prev = c.execute("SELECT variant FROM mission_attempts WHERE user_id=%s AND mission_id=%s ORDER BY started_at DESC LIMIT 1",
                         (user["id"], mission_id)).fetchone()
    if st["state"] == "locked":
        raise HTTPException(403, {"code": "locked", "requirements": st["requirements"]})
    rng = random.Random()
    variant = content.mission_variant(rng)
    while prev and variant == prev["variant"]:  # replays always bring a different request
        variant = content.mission_variant(rng)
    lab = _open_lab(user["id"], content.MISSION_1["dataset"])
    aid = uuid.uuid4()
    with tx() as c:
        c.execute("INSERT INTO mission_attempts(id,user_id,mission_id,variant,lab_session_id) VALUES (%s,%s,%s,%s,%s)",
                  (aid, user["id"], mission_id, Jsonb(variant), lab["id"]))
    m = content.MISSION_1
    return {"attempt_id": str(aid), "lab": lab, "mission": {"id": m["id"], "title": m["title"], "company": m["company"],
            "time_limit_s": m["time_limit_s"], "budget": m["budget"], "people": m["people"], "competencies": m["competencies"]},
            "brief": content.mission_brief(variant), "hint_costs": [100, 200, 300]}


@app.post("/v1/missions/attempts/{attempt_id}/meeting")
def meeting(attempt_id: str, body: MeetingIn, user=Depends(current_user)):
    if body.choice not in content.MEETING_FEEDBACK:
        raise HTTPException(422, "invalid_choice")
    with tx() as c:
        a = _attempt(c, attempt_id, user)
        if a["meeting_choice"] is None:
            c.execute("UPDATE mission_attempts SET meeting_choice=%s WHERE id=%s", (body.choice, a["id"]))
    expr, text = content.MEETING_FEEDBACK[body.choice]
    return {"expression": expr, "text": text}


@app.post("/v1/missions/attempts/{attempt_id}/hint")
def hint(attempt_id: str, user=Depends(current_user)):
    with tx() as c:
        a = _attempt(c, attempt_id, user)
        if a["finished_at"]:
            raise HTTPException(409, "attempt_finished")
        if a["hints_used"] >= len(content.MISSION_HINTS):
            raise HTTPException(409, "no_more_hints")
        c.execute("UPDATE mission_attempts SET hints_used=hints_used+1 WHERE id=%s", (a["id"],))
    lvl = a["hints_used"]
    return {"level": lvl + 1, "of": len(content.MISSION_HINTS), "cost": [100, 200, 300][lvl], "expression": "thinking",
            "text": content.MISSION_HINTS[lvl](a["variant"])}


@app.post("/v1/missions/attempts/{attempt_id}/submit")
def submit(attempt_id: str, body: SqlIn, user=Depends(current_user)):
    rate_limit(f"submit:{user['id']}", 12)
    with tx() as c:
        a = _attempt(c, attempt_id, user)
        if a["finished_at"]:
            raise HTTPException(409, "attempt_finished")
        c.execute("UPDATE mission_attempts SET submissions=submissions+1 WHERE id=%s", (a["id"],))
    v = a["variant"]
    g = grading.grade_query(content.MISSION_1["dataset"], body.sql, content.mission_reference(v), 2, context=v)
    m = content.MISSION_1
    with tx() as c:
        a = _attempt(c, attempt_id, user)
        comps = m["competencies"]
        hints = a["hints_used"]
        weight = [1.0, 0.7, 0.4, 0.2][min(hints, 3)]
        if not g["passed"]:
            progress.add_evidence(c, user["id"], comps, False, 1.0 if hints == 0 else 0.5)
            return {"passed": False, "coach": g["coach"], "checks": [{k: x[k] for k in ("dataset", "ok")} for x in g["checks"]],
                    "budget_penalty": 50}
        elapsed = (datetime.now(timezone.utc) - a["started_at"]).total_seconds()
        spent = sum([100, 200, 300][:hints]) + 50 * (a["submissions"] - 1)
        t_score = 15 if elapsed <= m["time_limit_s"] else max(0, round(15 * (1 - (elapsed - m["time_limit_s"]) / m["time_limit_s"])))
        b_score = round(15 * max(0, m["budget"] - spent) / m["budget"])
        proc = []  # procedure: how the player worked, not only the final answer
        proc.append(("Exploraste la tabla antes de resolver", bool(a["explored"]) or a["meeting_choice"] == "explore"))
        proc.append(("Aclaraste requisitos con el cliente", a["meeting_choice"] == "ask"))
        proc.append(("Probaste la consulta antes de entregarla", a["runs"] >= 1))
        proc.append(("Sin pistas", hints == 0))
        p_score = 5 * sum(1 for _, ok in proc if ok)
        score = min(100, 50 + t_score + b_score + p_score)
        grade = "A+" if score >= 95 else "A" if score >= 88 else "B" if score >= 78 else "C" if score >= 68 else "D"
        c.execute("UPDATE mission_attempts SET finished_at=now(), passed=true, grade=%s, score=%s, report=%s WHERE id=%s",
                  (grade, score, Jsonb({"proc": proc, "elapsed": elapsed, "spent": spent}), a["id"]))
        progress.add_evidence(c, user["id"], comps, True, weight)
        prev = c.execute("SELECT completed_at, best_score FROM node_progress WHERE user_id=%s AND node_id=%s", (user["id"], m["id"])).fetchone()
        first = prev is None or prev["completed_at"] is None
        c.execute("""INSERT INTO node_progress(user_id,node_id,completed_at,best_grade,best_score,plays) VALUES (%s,%s,now(),%s,%s,1)
                     ON CONFLICT (user_id,node_id) DO UPDATE SET plays=node_progress.plays+1,
                       completed_at=COALESCE(node_progress.completed_at, now()),
                       best_grade=CASE WHEN COALESCE(node_progress.best_score,0) < EXCLUDED.best_score THEN EXCLUDED.best_grade ELSE node_progress.best_grade END,
                       best_score=GREATEST(COALESCE(node_progress.best_score,0), EXCLUDED.best_score)""",
                  (user["id"], m["id"], grade, score))
        xp = round((200 if first else 60) * (1 - 0.15 * hints)) + score
        progress.add_xp(c, user["id"], xp, f"mission:{m['id']}")
        new = [x for x, cond in (("first_mission", True), ("no_hints", hints == 0), ("debugger", a["errors"] > 0 or a["submissions"] > 1),
                                 ("careful", bool(a["explored"]) or a["meeting_choice"] == "explore")) if cond and progress.unlock(c, user["id"], x)]
        mastery = {r["competency"]: round(r["p_known"], 3) for r in
                   c.execute("SELECT competency, p_known FROM competency_state WHERE user_id=%s AND competency = ANY(%s)", (user["id"], comps))}
    lab_id = a["lab_session_id"]
    return {"passed": True, "grade": grade, "score": score, "xp": xp, "elapsed_s": round(elapsed), "spent": spent,
            "budget": m["budget"], "time_limit_s": m["time_limit_s"], "procedure": [{"label": l, "ok": ok} for l, ok in proc],
            "checks": [{k: x[k] for k in ("dataset", "ok")} for x in g["checks"]], "mastery": mastery,
            "threshold": content.MASTERY_THRESHOLD, "hints_used": hints, "lab_id": str(lab_id) if lab_id else None,
            "achievements": [{"code": x, "title": content.ACHIEVEMENTS[x][0], "description": content.ACHIEVEMENTS[x][1]} for x in new],
            "coach": {"expression": "celebrate", "text": f"¡Misión cumplida! Laura ya tiene su lista. Lo comprobé en tu base de datos y en dos ocultas: nota {grade}."}}


# ---------------------------------------------------------------------- exams ---
class ExamAnswer(BaseModel):
    task_id: str = Field(max_length=10)
    sql: str = Field(min_length=1, max_length=10_000)


EXAM_GRACE_S = 15  # network latency allowance after the time limit


def _exam_attempt(c, attempt_id: str, user) -> dict:
    try:
        uuid.UUID(attempt_id)
    except ValueError:
        raise HTTPException(404, "attempt_not_found")
    a = c.execute("SELECT * FROM exam_attempts WHERE id=%s AND user_id=%s", (attempt_id, user["id"])).fetchone()
    if a is None:
        raise HTTPException(404, "attempt_not_found")
    return a


@app.post("/v1/exams/{exam_id}/start")
def start_exam(exam_id: str, user=Depends(current_user)):
    e = content.EXAM
    if exam_id != e["id"]:
        raise HTTPException(404, "exam_not_found")
    with tx() as c:
        st = progress.node_state(content.NODES[exam_id], progress._completed(c, user["id"]), progress._mastery(c, user["id"]))
    if st["state"] == "locked":
        raise HTTPException(403, {"code": "locked", "requirements": st["requirements"]})
    variant = city.exam_variant(random.Random())
    lab = _open_lab(user["id"], e["dataset"])
    aid = uuid.uuid4()
    with tx() as c:
        c.execute("INSERT INTO exam_attempts(id,user_id,exam_id,variant,lab_session_id) VALUES (%s,%s,%s,%s,%s)",
                  (aid, user["id"], exam_id, Jsonb(variant), lab["id"]))
    return {"attempt_id": str(aid), "lab": lab,
            "exam": {"id": e["id"], "title": e["title"], "time_limit_s": e["time_limit_s"], "pass_mark": e["pass_mark"],
                     "total": len(e["tasks"])},
            "tasks": [city.exam_task(t, variant[t["id"]]) for t in e["tasks"]]}


@app.post("/v1/exams/attempts/{attempt_id}/answer")
def exam_answer(attempt_id: str, body: ExamAnswer, user=Depends(current_user)):
    """Grade one task. In an exam NOVA does not coach: the player only learns whether the answer holds on all datasets."""
    rate_limit(f"exam:{user['id']}", 30)
    e = content.EXAM
    task = next((t for t in e["tasks"] if t["id"] == body.task_id), None)
    if task is None:
        raise HTTPException(404, "task_not_found")
    with tx() as c:
        a = _exam_attempt(c, attempt_id, user)
    if a["finished_at"]:
        raise HTTPException(409, "attempt_finished")
    if (datetime.now(timezone.utc) - a["started_at"]).total_seconds() > e["time_limit_s"] + EXAM_GRACE_S:
        raise HTTPException(409, "time_over")
    g = grading.grade(e["dataset"], body.sql, city.exam_key(task, a["variant"][task["id"]]))
    with tx() as c:
        c.execute("UPDATE exam_attempts SET answers = answers || %s WHERE id=%s",
                  (Jsonb({task["id"]: {"correct": g["passed"], "sql": body.sql}}), a["id"]))
    return {"task_id": task["id"], "correct": g["passed"], "checks": [{k: x[k] for k in ("dataset", "ok")} for x in g["checks"]]}


@app.post("/v1/exams/attempts/{attempt_id}/finish")
def finish_exam(attempt_id: str, user=Depends(current_user)):
    e = content.EXAM
    with tx() as c:
        a = _exam_attempt(c, attempt_id, user)
        if a["finished_at"]:
            raise HTTPException(409, "attempt_finished")
        answers = a["answers"] or {}
        results = [{"id": t["id"], "title": t["title"], "correct": bool((answers.get(t["id"]) or {}).get("correct")),
                    "answered": t["id"] in answers} for t in e["tasks"]]
        right = sum(r["correct"] for r in results)
        passed = right >= e["pass_mark"]
        score = round(100 * right / len(results))
        elapsed = (datetime.now(timezone.utc) - a["started_at"]).total_seconds()
        rank_before = progress.rank_index(c, user["id"])
        # Exam answers are unassisted evidence: a wrong or missing answer counts against the competency too.
        for t, r in zip(e["tasks"], results):
            progress.add_evidence(c, user["id"], t["competencies"], r["correct"], 1.0)
        c.execute("UPDATE exam_attempts SET finished_at=now(), passed=%s, score=%s WHERE id=%s", (passed, score, a["id"]))
        xp = 0
        new = []
        if passed:
            prev = c.execute("SELECT completed_at FROM node_progress WHERE user_id=%s AND node_id=%s", (user["id"], e["id"])).fetchone()
            first = prev is None or prev["completed_at"] is None
            grade = "A+" if right == len(results) else "A" if right >= len(results) - 1 else "B"
            c.execute("""INSERT INTO node_progress(user_id,node_id,completed_at,best_grade,best_score,plays) VALUES (%s,%s,now(),%s,%s,1)
                         ON CONFLICT (user_id,node_id) DO UPDATE SET plays=node_progress.plays+1,
                           completed_at=COALESCE(node_progress.completed_at, now()),
                           best_grade=CASE WHEN COALESCE(node_progress.best_score,0) < EXCLUDED.best_score THEN EXCLUDED.best_grade ELSE node_progress.best_grade END,
                           best_score=GREATEST(COALESCE(node_progress.best_score,0), EXCLUDED.best_score)""",
                      (user["id"], e["id"], grade, score))
            xp = (300 if first else 60) + score
            progress.add_xp(c, user["id"], xp, f"exam:{e['id']}")
            new += [x for x, cond in (("city_exam", True), ("perfect_exam", right == len(results))) if cond and progress.unlock(c, user["id"], x)]
        else:
            c.execute("""INSERT INTO node_progress(user_id,node_id,plays) VALUES (%s,%s,1)
                         ON CONFLICT (user_id,node_id) DO UPDATE SET plays=node_progress.plays+1""", (user["id"], e["id"]))
        rank_after = progress.rank_index(c, user["id"])
        if rank_after > rank_before and progress.unlock(c, user["id"], "rank_junior"):
            new.append("rank_junior")
        mastery = {r["competency"]: round(r["p_known"], 3) for r in
                   c.execute("SELECT competency, p_known FROM competency_state WHERE user_id=%s AND competency = ANY(%s)",
                             (user["id"], content.RANK_1_COMPETENCIES))}
    weak = [content.COMPETENCIES[k] for k in content.RANK_1_COMPETENCIES if mastery.get(k, 0) < content.MASTERY_THRESHOLD]
    if not passed:
        text = f"Has acertado {right} de {len(results)}; para aprobar hacen falta {e['pass_mark']}. Repasa las tareas falladas y vuelve: cada intento trae tareas nuevas."
        expr = "concerned"
    elif rank_after > rank_before:
        text = "¡Enhorabuena! Has aprobado y demostrado dominio en todo SQL City: asciendes a Junior SQL Developer."
        expr = "celebrate"
    else:
        text = (f"¡Aprobado con {right} de {len(results)}! Para ascender te falta llegar al 90 % de dominio en: {', '.join(weak)}. "
                "Repite el examen o las lecciones de esos temas para demostrarlo.")
        expr = "happy"
    return {"passed": passed, "correct": right, "total": len(results), "pass_mark": e["pass_mark"], "score": score, "xp": xp,
            "elapsed_s": round(elapsed), "tasks": results, "mastery": mastery, "threshold": content.MASTERY_THRESHOLD,
            "rank_up": rank_after > rank_before, "rank": content.RANKS[rank_after][0],
            "achievements": [{"code": x, "title": content.ACHIEVEMENTS[x][0], "description": content.ACHIEVEMENTS[x][1]} for x in new],
            "coach": {"expression": expr, "text": text}}
