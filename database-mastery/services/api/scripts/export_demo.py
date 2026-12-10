"""Export the server's content and datasets for the browser demo build (apps/mobile/src/api/demo).

The demo runs real PostgreSQL in the browser (PGlite). It reuses exactly the same data and content as the API.
Run from services/api:  .venv/bin/python scripts/export_demo.py
"""
import json, pathlib, sys
from decimal import Decimal
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app import content as c, city  # noqa: E402

OUT = pathlib.Path(__file__).resolve().parents[3] / "apps/mobile/src/api/demo"


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, Decimal)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def script(seed):
    rows = c.retail_rows(seed)
    out = [c.RETAIL_DDL.strip()]
    for t in ("clientes", "productos", "pedidos"):
        vals = ",\n".join("(" + ",".join(lit(v) for v in r) + ")" for r in rows[t])
        out.append(f"INSERT INTO {t} VALUES\n{vals};")
    out.append("ANALYZE;")
    return "\n".join(out)


V = {"ciudad": "{ciudad}", "umbral": "{umbral}"}
data = {
    "datasets": {"retail": {str(s): script(s) for s in (c.VISIBLE_SEED, *c.HIDDEN_SEEDS)}},
    "visible_seed": c.VISIBLE_SEED, "hidden_seeds": list(c.HIDDEN_SEEDS), "ciudades": c.CIUDADES,
    "competencies": c.COMPETENCIES, "threshold": c.MASTERY_THRESHOLD, "ranks": c.RANKS,
    "territories": c.TERRITORIES, "lessons": c.LESSONS,
    "lesson_keys": [{"lesson": l, "step": s, **k} for (l, s), k in c.LESSON_KEYS.items()],
    "mission": {k: v for k, v in c.MISSION_1.items()},
    "brief_template": c.mission_brief({"ciudad": "{ciudad}", "umbral": 0}),
    "reference_template": "SELECT nombre, email, gasto_total FROM clientes WHERE ciudad = '{ciudad}' AND gasto_total > {umbral} ORDER BY gasto_total DESC",
    "meeting_feedback": c.MEETING_FEEDBACK,
    "hints": [h(V) for h in c.MISSION_HINTS],
    "achievements": c.ACHIEVEMENTS,
    "rank_competencies": c.RANK_1_COMPETENCIES,
    "exam": city.EXAM,
}
# The brief embeds the threshold in text; re-render it with a placeholder.
data["brief_template"] = json.loads(json.dumps(data["brief_template"], ensure_ascii=False).replace(" 0 €", " {umbral} €").replace("más de 0 €", "más de {umbral} €"))
# The demo draws exam variants the same way as city.exam_variant; make sure the templates use only those placeholders.
import random  # noqa: E402
for t in city.EXAM["tasks"]:
    v = city.exam_variant(random.Random(1))[t["id"]]
    city.exam_key(t, v), city.exam_task(t, v)
assert c.mission_reference({"ciudad": "X", "umbral": 300}) == data["reference_template"].format(ciudad="X", umbral=300)
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "content.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str))
print("wrote", OUT / "content.json", (OUT / "content.json").stat().st_size, "bytes")
