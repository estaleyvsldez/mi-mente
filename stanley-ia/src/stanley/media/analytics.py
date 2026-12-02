"""Content Analytics: métricas importadas de las plataformas y su análisis.

**Fuentes de datos:**
- exportaciones que descarga la persona (por ejemplo, la tabla CSV de YouTube Studio, con
  cabeceras en inglés o en español);
- valores introducidos a mano.
La lectura automática por API de cada plataforma está **pendiente** (no hay adaptadores).

**Análisis** (solo con lo que hay en los datos):
- contenido con mejor rendimiento: por visualizaciones, y por CTR con un mínimo de
  impresiones;
- problemas de retención: porcentaje medio visto, frente a la mediana del propio canal;
- temas: palabras de los títulos con mejor rendimiento frente a los peores;
- patrones de publicación: día y hora, con el tamaño de cada grupo;
- cambios: últimos 28 días frente a los 28 anteriores, si hay datos diarios.

Las recomendaciones citan los datos en los que se basan. Son asociaciones, no causas, y no
garantizan resultados.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from stanley.media.research import STOPWORDS

ALIASES: dict[str, tuple[str, ...]] = {
    "external_id": ("content", "contenido", "video", "vídeo", "video id", "id del vídeo"),
    "title": ("video title", "título del vídeo", "titulo del video", "title", "título"),
    "published_at": (
        "video publish time",
        "hora de publicación del vídeo",
        "published",
        "publicado",
        "fecha de publicación",
    ),
    "date": ("date", "fecha", "día", "day"),
    "views": ("views", "visualizaciones", "vistas", "reproducciones", "plays"),
    "watch_time_h": ("watch time (hours)", "tiempo de visualización (horas)"),
    "subscribers": (
        "subscribers",
        "suscriptores",
        "subscribers gained",
        "suscriptores ganados",
        "followers",
        "seguidores",
    ),
    "impressions": ("impressions", "impresiones"),
    "ctr_pct": (
        "impressions click-through rate (%)",
        "porcentaje de clics de las impresiones (%)",
        "ctr (%)",
        "ctr",
    ),
    "avg_view_duration_s": ("average view duration", "duración media de las visualizaciones"),
    "avg_pct_viewed": ("average percentage viewed (%)", "porcentaje medio visualizado (%)"),
    "likes": ("likes", "me gusta"),
    "comments": ("comments added", "comentarios añadidos", "comments", "comentarios"),
    "shares": ("shares", "veces compartido", "compartidos"),
    "revenue": ("estimated revenue (usd)", "ingresos estimados (usd)", "revenue", "ingresos"),
    "conversions": ("conversions", "conversiones"),
}
NUMERIC = (
    "views",
    "watch_time_h",
    "subscribers",
    "impressions",
    "ctr_pct",
    "avg_view_duration_s",
    "avg_pct_viewed",
    "likes",
    "comments",
    "shares",
    "revenue",
    "conversions",
)
MIN_IMPRESSIONS_FOR_CTR = 500
WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


class AnalyticsError(ValueError):
    pass


def _number(raw: str) -> float | None:
    text = raw.strip().replace(" ", "").replace("%", "")
    if not text or text in ("-", "—"):
        return None
    if re.fullmatch(r"\d+(:\d{2}){1,2}", text):  # duración h:mm:ss o mm:ss
        parts = [int(p) for p in text.split(":")]
        while len(parts) < 3:
            parts.insert(0, 0)
        return float(parts[0] * 3600 + parts[1] * 60 + parts[2])
    if "," in text and "." in text:
        text = (
            text.replace(",", "")
            if text.rfind(".") > text.rfind(",")
            else text.replace(".", "").replace(",", ".")
        )
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def parse_export(raw: bytes) -> dict[str, Any]:
    """CSV exportado → filas normalizadas. Columnas reconocidas por sus nombres habituales."""
    text = raw.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = next(reader, None)
    if not header:
        raise AnalyticsError("El archivo está vacío")
    lower = [h.strip().lower() for h in header]
    cols = {
        key: lower.index(alias)
        for key, names in ALIASES.items()
        for alias in names
        if alias in lower
    }
    if "external_id" not in cols and "title" not in cols and "date" not in cols:
        raise AnalyticsError(f"No se reconoce la exportación. Cabecera: {header[:10]}")
    rows, skipped = [], 0
    for line in reader:
        if not any(c.strip() for c in line):
            continue
        cell = {k: line[i].strip() if i < len(line) else "" for k, i in cols.items()}
        if (
            cell.get("external_id", "").lower() == "total"
            or cell.get("date", "").lower() == "total"
        ):
            skipped += 1  # fila de totales de la exportación
            continue
        values = {k: v for k in NUMERIC if k in cell and (v := _number(cell[k])) is not None}
        rows.append(
            {
                "external_id": cell.get("external_id") or cell.get("title") or cell.get("date", ""),
                "title": cell.get("title", ""),
                "date": _date(cell.get("date", "")) or "total",
                "published_at": cell.get("published_at", ""),
                "values": values,
            }
        )
    return {
        "rows": rows,
        "columns": sorted(cols),
        "skipped_total_rows": skipped,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _date(text: str) -> str | None:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _publish_dt(text: str) -> datetime | None:
    for fmt in ("%b %d, %Y", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(text.strip()[:19], fmt)
        except ValueError:
            continue
    return None


def analyze(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Análisis de las filas importadas (agregadas por contenido)."""
    if not rows:
        return {"contents": 0, "note": "Sin métricas importadas"}
    per: dict[str, dict[str, Any]] = {}
    for r in rows:
        item = per.setdefault(
            r["external_id"],
            {
                "external_id": r["external_id"],
                "title": r["title"],
                "published_at": r["published_at"],
                "values": Counter(),
            },
        )
        for k, v in r["values"].items():
            if k in ("ctr_pct", "avg_pct_viewed", "avg_view_duration_s"):
                item.setdefault("_rates", defaultdict(list))[k].append(v)
            else:
                item["values"][k] += v
    items = []
    for item in per.values():
        values = dict(item["values"])
        for k, vs in item.pop("_rates", {}).items():
            values[k] = statistics.fmean(vs)
        items.append(item | {"values": values})
    return {
        "contents": len(items),
        "totals": {
            k: sum(i["values"].get(k, 0) for i in items)
            for k in (
                "views",
                "watch_time_h",
                "subscribers",
                "likes",
                "comments",
                "shares",
                "revenue",
            )
            if any(k in i["values"] for i in items)
        },
        "top_by_views": _top(items, "views"),
        "top_by_ctr": _top(
            [i for i in items if i["values"].get("impressions", 0) >= MIN_IMPRESSIONS_FOR_CTR],
            "ctr_pct",
        ),
        "retention": _retention(items),
        "topics": _topics(items),
        "publishing": _publishing(items),
        "change": _change(rows),
        "recommendations": _recommendations(items),
        "basis": "Datos importados; asociaciones observadas, no causas",
    }


def _top(items: list[dict[str, Any]], key: str, n: int = 5) -> list[dict[str, Any]]:
    ranked = sorted((i for i in items if key in i["values"]), key=lambda i: -i["values"][key])
    return [
        {"title": i["title"] or i["external_id"], key: round(i["values"][key], 2)}
        for i in ranked[:n]
    ]


def _retention(items: list[dict[str, Any]]) -> dict[str, Any]:
    pct = [i for i in items if "avg_pct_viewed" in i["values"]]
    if len(pct) < 3:
        return {"note": "Hacen falta al menos 3 contenidos con «porcentaje medio visto»"}
    median = statistics.median(i["values"]["avg_pct_viewed"] for i in pct)
    weak = [
        {"title": i["title"], "avg_pct_viewed": round(i["values"]["avg_pct_viewed"], 1)}
        for i in pct
        if i["values"]["avg_pct_viewed"] < 0.75 * median
    ]
    return {"median_pct_viewed": round(median, 1), "below_75pct_of_median": weak}


def _topics(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ranked = sorted(
        (i for i in items if "views" in i["values"] and i["title"]),
        key=lambda i: -i["values"]["views"],
    )
    if len(ranked) < 8:
        return []
    q = len(ranked) // 4
    top, bottom = ranked[:q], ranked[-q:]

    def terms(group: list[dict[str, Any]]) -> Counter[str]:
        return Counter(
            w
            for i in group
            for w in set(re.findall(r"[a-záéíóúñü0-9]{4,}", i["title"].lower()))
            if w not in STOPWORDS
        )

    t, b = terms(top), terms(bottom)
    return [
        {"term": w, "in_top_quartile": n, "in_bottom_quartile": b.get(w, 0)}
        for w, n in t.most_common(15)
        if n >= 2 and n > b.get(w, 0)
    ]


def _publishing(items: list[dict[str, Any]]) -> dict[str, Any]:
    by_day: dict[str, list[float]] = defaultdict(list)
    for i in items:
        dt = _publish_dt(i["published_at"])
        if dt and "views" in i["values"]:
            by_day[WEEKDAYS[dt.weekday()]].append(i["values"]["views"])
    return {
        d: {"contents": len(v), "median_views": statistics.median(v)} for d, v in by_day.items()
    }


def _change(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    daily = [r for r in rows if r["date"] != "total" and "views" in r["values"]]
    if not daily:
        return None
    last = max(date.fromisoformat(r["date"]) for r in daily)
    cut, start = last - timedelta(days=28), last - timedelta(days=56)
    recent = sum(r["values"]["views"] for r in daily if date.fromisoformat(r["date"]) > cut)
    previous = sum(
        r["values"]["views"] for r in daily if start < date.fromisoformat(r["date"]) <= cut
    )
    return {
        "until": last.isoformat(),
        "views_last_28d": recent,
        "views_previous_28d": previous,
        "change_pct": round(100 * (recent - previous) / previous, 1) if previous else None,
    }


def _recommendations(items: list[dict[str, Any]]) -> list[dict[str, str]]:
    out = []
    ctr = [
        i
        for i in items
        if i["values"].get("impressions", 0) >= MIN_IMPRESSIONS_FOR_CTR and "ctr_pct" in i["values"]
    ]
    if len(ctr) >= 3:
        median = statistics.median(i["values"]["ctr_pct"] for i in ctr)
        low = [i for i in ctr if i["values"]["ctr_pct"] < 0.7 * median]
        for i in low[:3]:
            out.append(
                {
                    "content": i["title"],
                    "suggestion": "Revisar título y miniatura",
                    "evidence": f"CTR {i['values']['ctr_pct']:.1f} % frente a la mediana "
                    f"{median:.1f} % ({int(i['values']['impressions'])} impresiones)",
                }
            )
    ret = _retention(items)
    for w in ret.get("below_75pct_of_median", [])[:3]:
        out.append(
            {
                "content": w["title"],
                "suggestion": "Revisar el inicio y el ritmo del vídeo",
                "evidence": f"{w['avg_pct_viewed']} % visto de media frente a la mediana "
                f"{ret['median_pct_viewed']} %",
            }
        )
    return out
