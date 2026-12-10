"""Server-side grading: compare real result sets and turn real PostgreSQL errors into specific coaching from NOVA.

NOVA explains what is wrong and asks a guiding question; it never reveals the reference solution.
"""

from __future__ import annotations

import re
from collections import Counter

from . import labs
from .content import CIUDADES, HIDDEN_SEEDS, VISIBLE_SEED


def _norm(v) -> str:
    if v is None:
        return "∅"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        return f"{round(float(v), 2):.2f}"
    return str(v)


def _sort_key(v: str):
    try:
        return (0, float(v), "")
    except ValueError:
        return (1, 0.0, v)  # dates and text sort as text (ISO dates sort correctly)


def compare(user: dict | None, ref: dict | None, order_col: int | None) -> dict | None:
    """None if equal; otherwise a structured difference."""
    u_cols = [c["name"] for c in (user or {}).get("columns", [])]
    r_cols = [c["name"] for c in (ref or {}).get("columns", [])]
    if user is None and ref is not None:
        return {"kind": "no_result"}
    if user is not None and ref is not None and len(u_cols) != len(r_cols):
        return {"kind": "columns", "got": u_cols, "expected": r_cols}
    u_rows = [tuple(_norm(v) for v in r) for r in (user or {}).get("rows", [])]
    r_rows = [tuple(_norm(v) for v in r) for r in (ref or {}).get("rows", [])]
    cu, cr = Counter(u_rows), Counter(r_rows)
    if cu != cr:
        extra, missing = cu - cr, cr - cu
        return {"kind": "rows", "got": len(u_rows), "expected": len(r_rows),
                "extra": sum(extra.values()), "missing": sum(missing.values()),
                "extra_sample": [list(x) for x in list(extra.elements())[:3]], "columns": u_cols}
    if order_col is not None and [r[order_col] for r in u_rows] != [r[order_col] for r in r_rows]:
        asc = [r[order_col] for r in sorted(r_rows, key=lambda r: _sort_key(r[order_col]))]
        return {"kind": "order", "reversed": [r[order_col] for r in u_rows] == asc}
    return None


def coach_error(err: dict, query: str) -> dict:
    """Specific explanation for a real PostgreSQL error (by SQLSTATE)."""
    st, msg = err.get("sqlstate") or "", err.get("message") or ""
    m = re.search(r'column "([^"]+)" does not exist', msg)
    if st == "42703" and m:
        name = m.group(1)
        if name.lower() in {c.lower() for c in CIUDADES} or re.search(rf"=\s*{re.escape(name)}\b", query, re.I):
            return {"expression": "thinking", "code": "unquoted_text",
                    "text": f"PostgreSQL cree que «{name}» es el nombre de una columna. Cuando escribes un texto como valor, ¿con qué lo rodeas para que el motor sepa que es texto?"}
        return {"expression": "thinking", "code": "unknown_column",
                "text": f"La columna «{name}» no existe en esa tabla. Abre el explorador: ¿cómo se llama exactamente la columna que buscas?"}
    if st == "42P01":
        t = re.search(r'relation "([^"]+)" does not exist', msg)
        return {"expression": "thinking", "code": "unknown_table",
                "text": f"No hay ninguna tabla llamada «{t.group(1) if t else '?'}». Revisa el explorador: los nombres deben coincidir exactamente."}
    if st == "42601":
        near = re.search(r'at or near "([^"]*)"', msg)
        tok = near.group(1) if near else ""
        extra = " ¿Falta una coma entre columnas, o una palabra clave como FROM o WHERE?" if tok else " ¿Se ha quedado algo a medias al final?"
        return {"expression": "thinking", "code": "syntax", "text": f"Hay un error de sintaxis cerca de «{tok or 'el final'}».{extra}"}
    if st in ("22P02", "42883"):
        return {"expression": "thinking", "code": "types",
                "text": "Estás mezclando tipos: números con números y textos (entre comillas) con textos. ¿Qué tipo tiene la columna que comparas?"}
    if st == "42803":
        return {"expression": "thinking", "code": "grouping",
                "text": "Cada columna del SELECT tiene que estar en GROUP BY o dentro de una función de agregado (count, sum…). ¿Cuál se te ha escapado?"}
    if st == "23503":
        return {"expression": "concerned", "code": "foreign_key",
                "text": "La clave foránea lo ha impedido: ese valor apunta a una fila que no existe en la otra tabla. ¿Existe de verdad ese id?"}
    if st == "23505":
        return {"expression": "thinking", "code": "unique", "text": "Ese valor ya existe y la columna no admite repetidos (clave primaria o UNIQUE). ¿Has usado un id o email que ya estaba?"}
    if st == "23502":
        return {"expression": "thinking", "code": "not_null", "text": "Una columna obligatoria (NOT NULL) se ha quedado sin valor. ¿Has incluido todas las columnas que pide la tabla?"}
    if st == "23514":
        return {"expression": "thinking", "code": "check", "text": "Una regla de la tabla (CHECK) rechaza ese valor, por ejemplo una cantidad negativa. Revisa los números."}
    if st == "57014":
        return {"expression": "concerned", "code": "timeout", "text": "La consulta tardó demasiado y el laboratorio la canceló. ¿Estás pidiendo más datos de los necesarios?"}
    if st.startswith("42501") or st == "42501":
        return {"expression": "concerned", "code": "permission", "text": "No tienes permiso para eso en este laboratorio. Céntrate en las tablas de la misión."}
    return {"expression": "concerned", "code": "other", "text": f"PostgreSQL ha devuelto un error: {msg}. Léelo con calma: suele decir exactamente qué falla."}


def coach_diff(diff: dict, context: dict | None = None) -> dict:
    ctx = context or {}
    k = diff["kind"]
    if k == "no_result":
        return {"expression": "thinking", "code": "no_result", "text": "Tu última instrucción no devuelve filas. La respuesta tiene que ser una consulta SELECT."}
    if k == "columns":
        return {"expression": "thinking", "code": "columns",
                "text": f"Devuelves {len(diff['got'])} columnas y el ticket pide {len(diff['expected'])}. Vuelve a leer qué datos necesita exactamente."}
    if k == "rows":
        city = ctx.get("ciudad")
        if city and diff["extra"] and diff.get("columns"):
            return {"expression": "thinking", "code": "too_many",
                    "text": f"Te sobran {diff['extra']} filas. ¿Has comprobado las dos condiciones: la ciudad ({city}) y el gasto mínimo?"}
        if diff["extra"] and not diff["missing"]:
            return {"expression": "thinking", "code": "too_many", "text": f"Te sobran {diff['extra']} filas. ¿Qué condición falta en tu WHERE?"}
        if diff["missing"] and not diff["extra"]:
            return {"expression": "thinking", "code": "too_few",
                    "text": f"Te faltan {diff['missing']} filas. ¿Es tu condición demasiado estricta? Fíjate en el operador (>, >=) y en el valor."}
        return {"expression": "thinking", "code": "mismatch",
                "text": f"Hay diferencias: {diff['extra']} filas que no deberían estar y {diff['missing']} que faltan. Compara tus condiciones con el ticket."}
    if k == "order":
        if diff.get("reversed"):
            return {"expression": "thinking", "code": "order_dir", "text": "Las filas son correctas, pero están de menor a mayor. ¿Qué palabra invierte el orden?"}
        return {"expression": "thinking", "code": "order", "text": "Las filas son correctas, pero el orden no. ¿Has usado ORDER BY con la columna adecuada?"}
    return {"expression": "concerned", "code": "unknown", "text": "El resultado no coincide con lo que se pide."}


def grade_query(dataset: str, query: str, reference: str, order_col: int | None, visible_result: dict | None = None,
                context: dict | None = None) -> dict:
    """Grade on the visible dataset and on every hidden dataset (fresh isolated copies)."""
    checks = []
    for label, seed in (("visible", VISIBLE_SEED), *((f"oculto {i + 1}", s) for i, s in enumerate(HIDDEN_SEEDS))):
        lab = labs.provision(dataset, seed)
        try:
            ref = labs.execute(lab, reference, max_rows=5000)   # reference is read-only: run it first, same copy
            user = labs.execute(lab, query, max_rows=5000)
        finally:
            labs.destroy(lab)
        assert ref["ok"], f"reference failed: {ref}"
        if not user["ok"]:
            checks.append({"dataset": label, "ok": False, "coach": coach_error(user["error"], query), "error": user["error"]})
            break
        diff = compare(user["result"], ref["result"], order_col)
        checks.append({"dataset": label, "ok": diff is None, "coach": coach_diff(diff, context) if diff else None,
                       "rows": len((user["result"] or {}).get("rows", []))})
        if diff is not None:
            break
    passed = len(checks) == 1 + len(HIDDEN_SEEDS) and all(c["ok"] for c in checks)
    first_bad = next((c for c in checks if not c["ok"]), None)
    return {"passed": passed, "checks": checks, "coach": first_bad["coach"] if first_bad else None}


def coach_state(diff: dict) -> dict:
    if diff["kind"] == "rows":
        return {"expression": "thinking", "code": "state",
                "text": f"La tabla no ha quedado como pide el ticket: {diff['missing']} filas no tienen el valor esperado"
                        f" y {diff['extra']} han quedado distintas. Revisa qué filas tocas y con qué valores."}
    return {"expression": "thinking", "code": "state", "text": "La tabla no ha quedado como pide el ticket."}


def grade_state(dataset: str, query: str, reference: str, check: str) -> dict:
    """Grade statements that change data: run the reference and the player's SQL on separate fresh copies of each
    dataset (visible and hidden) and compare the resulting state, read with the same check query."""
    checks = []
    for label, seed in (("visible", VISIBLE_SEED), *((f"oculto {i + 1}", s) for i, s in enumerate(HIDDEN_SEEDS))):
        ref_lab, user_lab = labs.provision(dataset, seed), labs.provision(dataset, seed)
        try:
            ran = labs.execute(ref_lab, reference)
            assert ran["ok"], f"reference failed: {ran}"
            ref = labs.execute(ref_lab, check, max_rows=5000)
            user = labs.execute(user_lab, query)
            after = labs.execute(user_lab, check, max_rows=5000) if user["ok"] else None
        finally:
            labs.destroy(ref_lab)
            labs.destroy(user_lab)
        if not user["ok"]:
            checks.append({"dataset": label, "ok": False, "coach": coach_error(user["error"], query), "error": user["error"]})
            break
        diff = compare(after["result"], ref["result"], None)
        checks.append({"dataset": label, "ok": diff is None, "coach": coach_state(diff) if diff else None})
        if diff is not None:
            break
    passed = len(checks) == 1 + len(HIDDEN_SEEDS) and all(c["ok"] for c in checks)
    first_bad = next((c for c in checks if not c["ok"]), None)
    return {"passed": passed, "checks": checks, "coach": first_bad["coach"] if first_bad else None}


def grade(dataset: str, query: str, key: dict, context: dict | None = None) -> dict:
    """Grade an answer against an answer key: result or state, then the procedure the key requires, then targeted tips.

    key: reference, order_col, mode ("result" | "state"), check (state mode), require {regex, text}, tips [{when, unless, text}]."""
    if key.get("mode") == "state":
        g = grade_state(dataset, query, key["reference"], key["check"])
    else:
        g = grade_query(dataset, query, key["reference"], key.get("order_col"), context=context)
    req = key.get("require")
    if g["passed"] and req and not re.search(req["regex"], query, re.I):
        g = {**g, "passed": False, "coach": {"expression": "thinking", "code": "procedure", "text": req["text"]}}
    if not g["passed"]:
        for tip in key.get("tips") or []:
            if re.search(tip["when"], query, re.I | re.M) and not (tip.get("unless") and re.search(tip["unless"], query, re.I)):
                g = {**g, "coach": {"expression": "thinking", "code": "tip", "text": tip["text"]}}
                break
    return g
