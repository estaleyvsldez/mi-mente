"""Research Engine: fuentes, afirmaciones clasificadas e informes sin datos inventados.

- **Tipo de cada afirmación:** ``fact`` (hecho), ``opinion`` u ``hypothesis``. Un ``fact``
  **exige una fuente registrada**; sin ella no se guarda como hecho.
- **Verificación:** ``pendiente``, ``verificado`` o ``refutado``. La decide una persona. Un
  hecho con una sola fuente se marca «fuente única» en el informe.
- **Público:** las preguntas del público salen de **comentarios reales** que se importan
  (exportaciones o copias); no se suponen.
- **Competidores:** se analizan con los datos que se registran (títulos, fechas,
  visualizaciones).
- **Tendencias:** necesitan un proveedor externo (YouTube Data API, Google Trends…), hoy
  **pendiente**. El informe lo dice en vez de inventarlas.
"""

from __future__ import annotations

import csv
import io
import re
import statistics
from collections import Counter
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from stanley.backend.db import Database
from stanley.backend.db.models import MediaClaim, MediaSource

SOURCE_KINDS = (
    "articulo",
    "estudio",
    "fuente_oficial",
    "video",
    "libro",
    "entrevista",
    "datos",
    "nota_propia",
)
RELIABILITY = ("alta", "media", "baja", "desconocida")
PENDING_RESEARCH = {
    "web_search": "Búsqueda web: requiere un proveedor de búsqueda o un modelo con navegación",
    "trends": "Tendencias: requiere YouTube Data API o Google Trends (credenciales y red)",
    "competitor_stats": "Estadísticas automáticas de competidores: requiere la API de cada "
    "plataforma; mientras tanto, registra o importa sus datos",
}
_STOPWORDS_TEXT = (
    "de la el en y a los las del un una que por con para es se no lo al como más o su sus "
    "esto esta este pero muy hay the of and to in is for on with how what why this that you "
    "your mi tu cómo como qué cuál cuáles cuándo dónde quién puedo puede hacer tiene tengo "
    "sobre otra otro cosa algo gracias"
)
STOPWORDS = frozenset(_STOPWORDS_TEXT.split())


class ResearchError(ValueError):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind


class SourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=300)
    url: str = Field(default="", max_length=1000)
    author: str = Field(default="", max_length=200)
    published: str = Field(default="", max_length=30)
    kind: str = "articulo"
    reliability: str = "desconocida"
    excerpt: str = Field(default="", max_length=8000)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        if value and not re.match(r"^https?://[^\s]+$", value):
            raise ValueError("La URL debe empezar por http:// o https://")
        return value

    @field_validator("kind")
    @classmethod
    def _kind(cls, value: str) -> str:
        if value not in SOURCE_KINDS:
            raise ValueError(f"Tipo de fuente desconocido. Opciones: {SOURCE_KINDS}")
        return value

    @field_validator("reliability")
    @classmethod
    def _rel(cls, value: str) -> str:
        if value not in RELIABILITY:
            raise ValueError(f"Fiabilidad desconocida. Opciones: {RELIABILITY}")
        return value


class ClaimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str = Field(default="", max_length=200)
    text: str = Field(min_length=3, max_length=4000)
    kind: Literal["fact", "opinion", "hypothesis"]
    source_id: str | None = Field(default=None, max_length=36)
    note: str = Field(default="", max_length=2000)


def source_dict(s: MediaSource) -> dict[str, Any]:
    return {
        "id": s.id,
        "title": s.title,
        "url": s.url,
        "author": s.author,
        "published": s.published,
        "kind": s.kind,
        "reliability": s.reliability,
        "excerpt": s.excerpt,
        "accessed_at": s.accessed_at.isoformat(),
        "added_by": s.added_by,
    }


def claim_dict(c: MediaClaim) -> dict[str, Any]:
    return {
        "id": c.id,
        "topic": c.topic,
        "text": c.text,
        "kind": c.kind,
        "source_id": c.source_id,
        "verification": c.verification,
        "note": c.note,
        "created_at": c.created_at.isoformat(),
    }


class Research:
    def __init__(self, db: Database) -> None:
        self.db = db

    def add_source(self, project_id: str, data: SourceIn, *, actor: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = MediaSource(project_id=project_id, added_by=actor, **data.model_dump())
            s.add(row)
            s.flush()
            return source_dict(row)

    def sources(self, project_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(select(MediaSource).where(MediaSource.project_id == project_id))
            return [source_dict(r) for r in rows]

    def add_claim(self, project_id: str, data: ClaimIn) -> dict[str, Any]:
        with self.db.transaction() as s:
            if data.source_id:
                source = s.get(MediaSource, data.source_id)
                if source is None or source.project_id != project_id:
                    raise ResearchError("Fuente inexistente en este proyecto", "not_found")
            elif data.kind == "fact":
                raise ResearchError(
                    "Un hecho necesita una fuente registrada. Sin fuente, guárdalo como "
                    "hipótesis u opinión"
                )
            row = MediaClaim(project_id=project_id, verification="pendiente", **data.model_dump())
            s.add(row)
            s.flush()
            return claim_dict(row)

    def verify_claim(self, claim_id: str, verification: str, note: str = "") -> dict[str, Any]:
        if verification not in ("pendiente", "verificado", "refutado"):
            raise ResearchError("Verificación: pendiente, verificado o refutado")
        with self.db.transaction() as s:
            row = s.get(MediaClaim, claim_id)
            if row is None:
                raise ResearchError("Afirmación inexistente", "not_found")
            if verification == "verificado" and row.kind == "fact" and not row.source_id:
                raise ResearchError("No se puede verificar un hecho sin fuente")
            row.verification = verification
            if note:
                row.note = note[:2000]
            return claim_dict(row)

    def claims(self, project_id: str, topic: str | None = None) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            query = select(MediaClaim).where(MediaClaim.project_id == project_id)
            if topic:
                query = query.where(MediaClaim.topic.ilike(f"%{topic}%"))
            return [claim_dict(r) for r in s.scalars(query.order_by(MediaClaim.created_at))]

    def report(self, project_id: str, topic: str = "") -> dict[str, Any]:
        """Informe: hechos con fuente, opiniones, hipótesis, huecos y lo que falta investigar."""
        claims = self.claims(project_id, topic or None)
        sources = {s["id"]: s for s in self.sources(project_id)}
        facts = [
            c | {"source": sources.get(c["source_id"] or "")}
            for c in claims
            if c["kind"] == "fact" and c["verification"] != "refutado"
        ]
        per_source = Counter(c["source_id"] for c in facts)
        gaps = []
        if not facts:
            gaps.append("No hay hechos con fuente sobre este tema: no se puede afirmar nada aún")
        if len(per_source) == 1 and facts:
            gaps.append("Todos los hechos vienen de una sola fuente: contrástalos")
        weak = [c["text"][:80] for c in facts if (c["source"] or {}).get("reliability") == "baja"]
        if weak:
            gaps.append(f"Hechos apoyados en fuentes de fiabilidad baja: {weak[:3]}")
        pending = [c["text"][:80] for c in facts if c["verification"] == "pendiente"]
        if pending:
            gaps.append(f"{len(pending)} hechos sin verificar por una persona")
        old = [
            s["title"]
            for s in sources.values()
            if _year(s["published"]) and _year(s["published"]) < date.today().year - 3  # type: ignore[operator]
        ]
        if old:
            gaps.append(f"Fuentes con más de 3 años (comprueba si siguen vigentes): {old[:3]}")
        return {
            "topic": topic,
            "facts": facts,
            "opinions": [c for c in claims if c["kind"] == "opinion"],
            "hypotheses": [c for c in claims if c["kind"] == "hypothesis"],
            "refuted": [c for c in claims if c["verification"] == "refutado"],
            "sources_used": len(per_source),
            "gaps": gaps,
            "not_available": PENDING_RESEARCH,
        }


def _year(text: str) -> int | None:
    m = re.match(r"^(\d{4})", text or "")
    return int(m.group(1)) if m else None


# --- público y competidores (con datos reales que aporta el usuario) ------------------------------
_QUESTION = re.compile(r"[^.!?\n]*\?")


def audience_questions(comments: str, limit: int = 30) -> dict[str, Any]:
    """Preguntas reales del público en un texto de comentarios (una línea por comentario)."""
    lines = [ln.strip() for ln in comments.splitlines() if ln.strip()]
    questions = [q.strip(" ¿¡-•*") for ln in lines for q in _QUESTION.findall(ln) if len(q) > 8]
    counts = Counter(q.lower() for q in questions)
    terms = Counter(
        w
        for q in questions
        for w in re.findall(r"[a-záéíóúñü0-9]{4,}", q.lower())
        if w not in STOPWORDS
    )
    return {
        "comments": len(lines),
        "questions": len(questions),
        "top_questions": [{"question": q, "times": n} for q, n in counts.most_common(limit)],
        "frequent_terms": [{"term": t, "times": n} for t, n in terms.most_common(20)],
        "basis": "preguntas literales encontradas en los comentarios aportados",
    }


def competitor_analysis(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Patrones en vídeos de competidores registrados (título, canal, fecha, visualizaciones)."""
    valid = [r for r in rows if r.get("title") and isinstance(r.get("views"), int | float)]
    if not valid:
        return {"videos": 0, "note": "Sin datos de competidores registrados"}
    views = [float(r["views"]) for r in valid]
    median = statistics.median(views)
    top = sorted(valid, key=lambda r: -float(r["views"]))[:10]
    words = Counter(
        w
        for r in top
        for w in re.findall(r"[a-záéíóúñü0-9]{4,}", str(r["title"]).lower())
        if w not in STOPWORDS
    )
    by_channel: dict[str, list[float]] = {}
    for r in valid:
        by_channel.setdefault(str(r.get("channel") or "?"), []).append(float(r["views"]))
    return {
        "videos": len(valid),
        "median_views": median,
        "top": top,
        "outliers": [r for r in valid if float(r["views"]) >= 3 * median][:10],
        "title_terms_in_top": [{"term": t, "times": n} for t, n in words.most_common(15)],
        "numbers_in_top_titles_pct": round(
            100 * sum(bool(re.search(r"\d", str(r["title"]))) for r in top) / len(top), 1
        ),
        "channels": {
            k: {"videos": len(v), "median_views": statistics.median(v)}
            for k, v in by_channel.items()
        },
        "note": "Asociaciones en los datos registrados; no explican por qué un vídeo funciona",
    }


def parse_competitor_csv(raw: bytes) -> list[dict[str, Any]]:
    """CSV con columnas title, channel, published, views (y opcional duration_s, url)."""
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    out = []
    for row in reader:
        clean = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        try:
            views = float(clean.get("views", "").replace(",", "").replace(".", "") or "nan")
        except ValueError:
            continue
        if views != views:  # NaN
            continue
        out.append(
            {
                "title": clean.get("title", ""),
                "channel": clean.get("channel", ""),
                "published": clean.get("published", ""),
                "views": int(views),
                "url": clean.get("url", ""),
            }
        )
    return out


def opportunities(
    questions: dict[str, Any], own_titles: list[str], competitors: dict[str, Any]
) -> list[dict[str, Any]]:
    """Temas con demanda observada (preguntas o competidores) que aún no cubre el proyecto."""
    own = " ".join(own_titles).lower()
    out = []
    for item in questions.get("frequent_terms", [])[:15]:
        if item["term"] not in own and item["times"] >= 2:
            out.append(
                {
                    "topic": item["term"],
                    "evidence": f"aparece en {item['times']} preguntas del público",
                    "kind": "pregunta del público sin contenido propio",
                }
            )
    for item in competitors.get("title_terms_in_top", [])[:10]:
        if item["term"] not in own and item["times"] >= 2:
            out.append(
                {
                    "topic": item["term"],
                    "evidence": f"en {item['times']} de los vídeos con más visualizaciones",
                    "kind": "tema de competidores con buen rendimiento sin cubrir",
                }
            )
    return out
