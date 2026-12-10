"""Mastery (Bayesian Knowledge Tracing), XP, levels, achievements, map states and the next recommended step."""

from __future__ import annotations

import math

import psycopg

from .content import ACHIEVEMENTS, COMPETENCIES, LESSONS, MASTERY_THRESHOLD, NODES, RANK_1_COMPETENCIES, RANKS, TERRITORIES

# BKT parameters (to be calibrated with real data, see ASSESSMENT.md §4).
P_INIT, P_TRANSIT, P_SLIP, P_GUESS = 0.10, 0.20, 0.10, 0.15


def bkt_update(p: float, correct: bool, weight: float) -> float:
    """Weighted BKT step. weight 1 = unassisted evidence; guided/hinted evidence counts less; 0 = no evidence."""
    if correct:
        post = p * (1 - P_SLIP) / (p * (1 - P_SLIP) + (1 - p) * P_GUESS)
    else:
        post = p * P_SLIP / (p * P_SLIP + (1 - p) * (1 - P_GUESS))
    post = post + (1 - post) * P_TRANSIT
    return min(0.99, max(0.01, p + weight * (post - p)))


def add_evidence(c: psycopg.Connection, user_id, comps: list[str], correct: bool, weight: float) -> None:
    if weight <= 0:
        return
    for comp in comps:
        row = c.execute("SELECT p_known FROM competency_state WHERE user_id=%s AND competency=%s FOR UPDATE", (user_id, comp)).fetchone()
        p = bkt_update(row["p_known"] if row else P_INIT, correct, weight)
        c.execute("""INSERT INTO competency_state(user_id, competency, p_known, evidence, unassisted) VALUES (%s,%s,%s,1,%s)
                     ON CONFLICT (user_id, competency) DO UPDATE SET p_known=EXCLUDED.p_known, evidence=competency_state.evidence+1,
                     unassisted=competency_state.unassisted+EXCLUDED.unassisted, updated_at=now()""",
                  (user_id, comp, p, 1 if (correct and weight >= 1) else 0))


def add_xp(c: psycopg.Connection, user_id, amount: int, reason: str) -> None:
    c.execute("INSERT INTO xp_ledger(user_id, amount, reason) VALUES (%s,%s,%s)", (user_id, amount, reason))


def unlock(c: psycopg.Connection, user_id, code: str) -> bool:
    cur = c.execute("INSERT INTO achievements(user_id, code) VALUES (%s,%s) ON CONFLICT DO NOTHING", (user_id, code))
    return cur.rowcount == 1


def level_for(xp: int) -> tuple[int, int, int]:
    """Level n needs 60*(n-1)^1.6 XP. Returns (level, xp at level start, xp at next level)."""
    need = lambda n: int(60 * (n - 1) ** 1.6)
    lvl = 1
    while need(lvl + 1) <= xp:
        lvl += 1
    return lvl, need(lvl), need(lvl + 1)


def _mastery(c, user_id) -> dict[str, dict]:
    rows = c.execute("SELECT competency, p_known, evidence, unassisted FROM competency_state WHERE user_id=%s", (user_id,)).fetchall()
    return {r["competency"]: r for r in rows}


def is_mastered(m: dict | None) -> bool:
    return bool(m) and m["p_known"] >= MASTERY_THRESHOLD and m["unassisted"] >= 1


def rank_index(c, user_id) -> int:
    """0 = Database Trainee. 1 = Junior SQL Developer: SQL City exam passed and every examined competency mastered."""
    done, mastery = _completed(c, user_id), _mastery(c, user_id)
    exam_passed = bool((done.get("sql-exam") or {}).get("completed_at"))
    return 1 if exam_passed and all(is_mastered(mastery.get(k)) for k in RANK_1_COMPETENCIES) else 0


def _completed(c, user_id) -> dict[str, dict]:
    rows = c.execute("SELECT * FROM node_progress WHERE user_id=%s", (user_id,)).fetchall()
    return {r["node_id"]: r for r in rows}


def node_state(node: dict, done: dict, mastery: dict) -> dict:
    missing_nodes = [n for n in node["requires_nodes"] if not (done.get(n) or {}).get("completed_at")]
    missing_mastery = [m for m in node["requires_mastery"] if not is_mastered(mastery.get(m))]
    reqs = [f"Completar «{NODES[n]['title']}»" for n in missing_nodes]
    reqs += [f"Dominio ≥ 90 % en {COMPETENCIES[m]} (ahora {round(100 * mastery.get(m, {}).get('p_known', 0.1))} %)" for m in missing_mastery]
    d = done.get(node["id"]) or {}
    if d.get("completed_at"):
        comps = node["competencies"]
        mastered = comps and all(mastery.get(x, {}).get("p_known", 0) >= MASTERY_THRESHOLD for x in comps)
        state = "mastered" if mastered else "completed"
    elif reqs:
        state = "locked"
    elif not node["implemented"]:
        state = "building"
    else:
        state = "available"
    return {"state": state, "requirements": reqs, "best_grade": d.get("best_grade"), "plays": d.get("plays", 0)}


def game_map(c, user_id) -> list[dict]:
    done, mastery = _completed(c, user_id), _mastery(c, user_id)
    out = []
    for i, t in enumerate(TERRITORIES):
        nodes = []
        for n in t["nodes"]:
            s = node_state(n, done, mastery)
            nodes.append({k: n[k] for k in ("id", "kind", "title", "minutes")} | {"company": n.get("company")} | s)
        unlocked = t["id"] == "sql-city"
        prog = sum(1 for n in nodes if n["state"] in ("completed", "mastered"))
        out.append({"id": t["id"], "name": t["name"], "tagline": t["tagline"], "accent": t["accent"], "unlocked": unlocked,
                    "stage": t["stage"], "progress": [prog, len(nodes)], "nodes": nodes,
                    "lock_reason": None if unlocked else f"Se abrirá en la etapa {t['stage']} del desarrollo, tras dominar los territorios anteriores."})
    return out


def profile(c, user) -> dict:
    uid = user["id"]
    xp = c.execute("SELECT COALESCE(SUM(amount),0) AS xp FROM xp_ledger WHERE user_id=%s", (uid,)).fetchone()["xp"]
    lvl, lo, hi = level_for(int(xp))
    mastery = _mastery(c, uid)
    done = _completed(c, uid)
    ach = {r["code"]: r["unlocked_at"] for r in c.execute("SELECT code, unlocked_at FROM achievements WHERE user_id=%s", (uid,))}
    stats = c.execute("""SELECT COUNT(*) FILTER (WHERE passed) AS missions_passed, COALESCE(SUM(runs),0) AS queries,
                         COALESCE(SUM(errors),0) AS errors, COALESCE(SUM(hints_used),0) AS hints
                         FROM mission_attempts WHERE user_id=%s""", (uid,)).fetchone()
    lessons_done = sum(1 for k, v in done.items() if k in LESSONS and v["completed_at"])
    nxt = next_step(done, mastery)
    rank = rank_index(c, uid)
    city = [n for t in TERRITORIES if t["id"] == "sql-city" for n in t["nodes"]]
    return {
        "user": {"id": str(uid), "display_name": user["display_name"], "is_guest": user["is_guest"], "onboarded": user["onboarded"]},
        "rank": {"index": rank, "title": RANKS[rank][0], "next": RANKS[rank + 1][0], "next_requirement": RANKS[rank + 1][1]},
        "ranks": [{"title": r[0], "requirement": r[1]} for r in RANKS],
        "xp": int(xp), "level": lvl, "level_floor": lo, "level_ceil": hi,
        "competencies": [{"id": k, "name": v, "p": round(mastery.get(k, {}).get("p_known", 0.0) if k in mastery else 0.0, 3),
                          "evidence": mastery.get(k, {}).get("evidence", 0), "unassisted": mastery.get(k, {}).get("unassisted", 0)}
                         for k, v in COMPETENCIES.items()],
        "mastery_threshold": MASTERY_THRESHOLD,
        "achievements": [{"code": k, "title": t, "description": d, "unlocked_at": ach[k].isoformat() if k in ach else None}
                         for k, (t, d) in ACHIEVEMENTS.items()],
        "stats": {"lessons_completed": lessons_done, "missions_passed": stats["missions_passed"], "queries": stats["queries"],
                  "errors": stats["errors"], "hints": stats["hints"]},
        "territory_progress": {"sql-city": [sum(1 for n in city if (done.get(n["id"]) or {}).get("completed_at")), len(city)]},
        "next": nxt,
    }


def next_step(done: dict, mastery: dict) -> dict:
    for t in TERRITORIES:
        for n in t["nodes"]:
            s = node_state(n, done, mastery)
            if s["state"] == "available":
                return {"node_id": n["id"], "kind": n["kind"], "title": n["title"], "company": n.get("company"),
                        "why": "Siguiente paso de tu ruta en SQL City."}
    # Everything is done: consolidate the weakest examined competency (the exam re-tests all of them with new tasks).
    weakest = min(RANK_1_COMPETENCIES, key=lambda m: mastery.get(m, {}).get("p_known", 0.0))
    p = mastery.get(weakest, {}).get("p_known", 0.0)
    if not all(is_mastered(mastery.get(k)) for k in RANK_1_COMPETENCIES):
        if weakest in ("SQL.SELECT", "SQL.WHERE", "SQL.ORDER"):
            return {"node_id": "sql-m1", "kind": "mission", "title": "Clientes VIP (nueva variante)", "company": "Global Retail",
                    "why": f"Para ascender necesitas 90 % en {COMPETENCIES[weakest]} (tienes {round(p * 100)} %). Cada repetición trae otro encargo."}
        return {"node_id": "sql-exam", "kind": "exam", "title": "Examen de SQL City (nuevas tareas)", "company": None,
                "why": f"Para ascender necesitas 90 % en {COMPETENCIES[weakest]} (tienes {round(p * 100)} %). Cada intento trae tareas nuevas."}
    return {"node_id": None, "kind": "building", "title": "Modeling Studio", "company": None,
            "why": "Has dominado SQL City. Los siguientes distritos llegan en próximas etapas del desarrollo."}
