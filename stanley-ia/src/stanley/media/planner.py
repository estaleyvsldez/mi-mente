"""Content Planner: proyectos, campañas, piezas de contenido, estados y calendario editorial.

Estados de una pieza y transiciones permitidas:
- el flujo normal es idea → planning → research → scripting → production → editing → review
  → ready → published;
- se puede volver atrás para rehacer (p. ej. review → editing);
- cualquier estado puede pasar a ``failed``, con su motivo, y desde ahí se puede retomar.

``published`` exige **evidencia**: la respuesta real de la API de la plataforma o la URL de una
publicación que hizo la persona por su cuenta. STANLEY no marca nada como publicado sin ella.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from stanley.backend.db import Database
from stanley.backend.db.models import (
    MediaCampaign,
    MediaContent,
    MediaContentEvent,
    MediaProject,
)
from stanley.media.formats import slug

STATES = (
    "idea",
    "planning",
    "research",
    "scripting",
    "production",
    "editing",
    "review",
    "ready",
    "published",
    "failed",
)
_FLOW = STATES[:9]
PLATFORMS = (
    "youtube",
    "youtube_shorts",
    "tiktok",
    "instagram_reels",
    "instagram_post",
    "instagram_carousel",
    "facebook",
    "x",
    "linkedin",
    "podcast",
    "blog",
    "other",
)
FORMATS = (
    "video_long",
    "short",
    "reel",
    "tiktok",
    "post",
    "carousel",
    "thread",
    "podcast",
    "article",
    "ad",
    "documentary",
    "tutorial",
)


class PlannerError(ValueError):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind


def allowed_transitions(current: str) -> list[str]:
    if current == "failed":
        return ["idea", "planning", "research", "scripting", "production", "editing"]
    if current == "published":
        return []  # una publicación real no se «despublica» desde aquí
    i = _FLOW.index(current)
    forward = [_FLOW[i + 1]] if i + 1 < len(_FLOW) - 1 else []  # «published» va aparte
    back = list(_FLOW[max(0, i - 3) : i])  # rehacer hasta tres pasos atrás
    publish = ["published"] if current == "ready" else []
    return [*forward, *back, *publish, "failed"]


class Frequency(BaseModel):
    model_config = ConfigDict(extra="forbid")
    per_week: int = Field(default=3, ge=1, le=21)
    weekdays: list[int] = Field(default_factory=list)  # 0 = lunes; vacío = repartir
    time: str = Field(default="18:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    timezone: str = "Europe/Madrid"

    @field_validator("weekdays")
    @classmethod
    def _days(cls, value: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in value):
            raise ValueError("Los días van de 0 (lunes) a 6 (domingo)")
        return sorted(set(value))

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Zona horaria desconocida: {value}") from exc
        return value


class ProjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=8000)
    goals: list[str] = Field(default_factory=list, max_length=20)
    audiences: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    categories: list[str] = Field(default_factory=list, max_length=50)
    platforms: list[str] = Field(default_factory=list, max_length=12)
    frequency: Frequency = Field(default_factory=Frequency)
    language: str = Field(default="es", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    brand_id: str | None = Field(default=None, max_length=36)
    glossary: list[dict[str, str]] = Field(default_factory=list, max_length=500)

    @field_validator("platforms")
    @classmethod
    def _platforms(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - set(PLATFORMS))
        if unknown:
            raise ValueError(f"Plataformas desconocidas: {unknown}. Opciones: {PLATFORMS}")
        return value


class CampaignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=200)
    objective: str = Field(default="", max_length=4000)
    start: datetime | None = None
    end: datetime | None = None
    platforms: list[str] = Field(default_factory=list, max_length=12)


class ContentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=300)
    description: str = Field(default="", max_length=8000)
    platform: str
    format: str
    category: str = Field(default="", max_length=100)
    language: str = Field(default="es", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    scheduled_at: datetime | None = None
    objective: str = Field(default="", max_length=4000)
    keywords: list[str] = Field(default_factory=list, max_length=30)
    campaign_id: str | None = Field(default=None, max_length=36)
    parent_id: str | None = Field(default=None, max_length=36)

    @field_validator("platform")
    @classmethod
    def _platform(cls, value: str) -> str:
        if value not in PLATFORMS:
            raise ValueError(f"Plataforma desconocida. Opciones: {PLATFORMS}")
        return value

    @field_validator("format")
    @classmethod
    def _format(cls, value: str) -> str:
        if value not in FORMATS:
            raise ValueError(f"Formato desconocido. Opciones: {FORMATS}")
        return value

    @field_validator("scheduled_at")
    @classmethod
    def _aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("La fecha debe incluir la zona horaria")
        return value


def project_dict(p: MediaProject) -> dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "slug": p.slug,
        "description": p.description,
        "goals": p.goals,
        "audiences": p.audiences,
        "categories": p.categories,
        "platforms": p.platforms,
        "frequency": p.frequency,
        "language": p.language,
        "glossary": p.glossary,
        "brand_id": p.brand_id,
        "owner": p.owner,
        "created_at": p.created_at.isoformat(),
        "updated_at": p.updated_at.isoformat(),
    }


def content_dict(c: MediaContent) -> dict[str, Any]:
    return {
        "id": c.id,
        "project_id": c.project_id,
        "campaign_id": c.campaign_id,
        "parent_id": c.parent_id,
        "title": c.title,
        "description": c.description,
        "platform": c.platform,
        "format": c.format,
        "status": c.status,
        "category": c.category,
        "language": c.language,
        "scheduled_at": c.scheduled_at.isoformat() if c.scheduled_at else None,
        "published_at": c.published_at.isoformat() if c.published_at else None,
        "objective": c.objective,
        "results": c.results,
        "keywords": c.keywords,
        "failure_reason": c.failure_reason,
        "allowed_transitions": allowed_transitions(c.status),
        "created_at": c.created_at.isoformat(),
        "updated_at": c.updated_at.isoformat(),
    }


def campaign_dict(c: MediaCampaign) -> dict[str, Any]:
    return {
        "id": c.id,
        "project_id": c.project_id,
        "name": c.name,
        "objective": c.objective,
        "start": c.start.isoformat() if c.start else None,
        "end": c.end.isoformat() if c.end else None,
        "platforms": c.platforms,
    }


_URL = re.compile(r"^https://[^\s]+$")


class Planner:
    def __init__(self, db: Database) -> None:
        self.db = db

    # --- proyectos --------------------------------------------------------------------------
    def create_project(self, data: ProjectIn, *, owner: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            base = slug(data.name)
            taken = set(s.scalars(select(MediaProject.slug)).all())
            unique, n = base, 2
            while unique in taken:
                unique, n = f"{base}-{n}", n + 1
            row = MediaProject(slug=unique, owner=owner, **data.model_dump(exclude={"frequency"}))
            row.frequency = data.frequency.model_dump()
            s.add(row)
            s.flush()
            return project_dict(row)

    def update_project(self, project_id: str, data: ProjectIn) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = self._project(s, project_id)
            for key, value in data.model_dump(exclude={"frequency"}).items():
                setattr(row, key, value)
            row.frequency = data.frequency.model_dump()
            return project_dict(row)

    def projects(self) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(select(MediaProject).order_by(MediaProject.created_at.desc()))
            return [project_dict(r) for r in rows]

    def project(self, project_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            return project_dict(self._project(s, project_id))

    @staticmethod
    def _project(s: Any, project_id: str) -> MediaProject:
        row = s.get(MediaProject, project_id)
        if row is None:
            raise PlannerError(f"Proyecto multimedia inexistente: {project_id}", "not_found")
        return row  # type: ignore[no-any-return]

    def set_memory_project(self, project_id: str, memory_project_id: str) -> None:
        with self.db.transaction() as s:
            self._project(s, project_id).memory_project_id = memory_project_id

    def memory_project_of(self, project_id: str) -> str | None:
        with self.db.transaction() as s:
            return self._project(s, project_id).memory_project_id

    # --- campañas ---------------------------------------------------------------------------
    def add_campaign(self, project_id: str, data: CampaignIn) -> dict[str, Any]:
        if data.start and data.end and data.end < data.start:
            raise PlannerError("La campaña termina antes de empezar")
        with self.db.transaction() as s:
            self._project(s, project_id)
            row = MediaCampaign(project_id=project_id, **data.model_dump())
            s.add(row)
            s.flush()
            return campaign_dict(row)

    def campaigns(self, project_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(select(MediaCampaign).where(MediaCampaign.project_id == project_id))
            return [campaign_dict(r) for r in rows]

    # --- contenidos -------------------------------------------------------------------------
    def add_content(self, project_id: str, data: ContentIn, *, actor: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            self._project(s, project_id)
            if data.campaign_id and s.get(MediaCampaign, data.campaign_id) is None:
                raise PlannerError("Campaña inexistente", "not_found")
            if data.parent_id and s.get(MediaContent, data.parent_id) is None:
                raise PlannerError("Contenido de origen inexistente", "not_found")
            row = MediaContent(project_id=project_id, status="idea", **data.model_dump())
            s.add(row)
            s.flush()
            s.add(MediaContentEvent(content_id=row.id, actor=actor, to_status="idea"))
            return content_dict(row)

    def update_content(self, content_id: str, data: ContentIn) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = self._content(s, content_id)
            for key, value in data.model_dump().items():
                setattr(row, key, value)
            return content_dict(row)

    def content(self, content_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = self._content(s, content_id)
            events = s.scalars(
                select(MediaContentEvent)
                .where(MediaContentEvent.content_id == content_id)
                .order_by(MediaContentEvent.id)
            )
            history = [
                {
                    "ts": e.ts.isoformat(),
                    "actor": e.actor,
                    "from": e.from_status,
                    "to": e.to_status,
                    "note": e.note,
                }
                for e in events
            ]
            return content_dict(row) | {"history": history}

    def contents(
        self, project_id: str, *, status: str | None = None, platform: str | None = None
    ) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            query = select(MediaContent).where(MediaContent.project_id == project_id)
            if status:
                query = query.where(MediaContent.status == status)
            if platform:
                query = query.where(MediaContent.platform == platform)
            rows = s.scalars(query.order_by(MediaContent.created_at.desc()))
            return [content_dict(r) for r in rows]

    @staticmethod
    def _content(s: Any, content_id: str) -> MediaContent:
        row = s.get(MediaContent, content_id)
        if row is None:
            raise PlannerError(f"Contenido inexistente: {content_id}", "not_found")
        return row  # type: ignore[no-any-return]

    def transition(
        self,
        content_id: str,
        to: str,
        *,
        actor: str,
        note: str = "",
        evidence: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Cambia el estado si la transición está permitida (y con evidencia si es publicar)."""
        if to not in STATES:
            raise PlannerError(f"Estado desconocido: {to}. Opciones: {STATES}")
        with self.db.transaction() as s:
            row = self._content(s, content_id)
            if to not in allowed_transitions(row.status):
                raise PlannerError(
                    f"No se puede pasar de «{row.status}» a «{to}». "
                    f"Permitido: {allowed_transitions(row.status)}",
                    "conflict",
                )
            if to == "failed" and not note.strip():
                raise PlannerError("Indica el motivo del fallo")
            if to == "published":
                self._check_publication(evidence or {})
                row.published_at = datetime.now(UTC)
                row.results = {**row.results, "publication": evidence}
            if to == "failed":
                row.failure_reason = note
            s.add(
                MediaContentEvent(
                    content_id=row.id,
                    actor=actor,
                    from_status=row.status,
                    to_status=to,
                    note=note[:2000],
                )
            )
            row.status = to
            return content_dict(row)

    @staticmethod
    def _check_publication(evidence: dict[str, Any]) -> None:
        kind = evidence.get("kind")
        if kind == "api" and evidence.get("post_id") and evidence.get("platform_response"):
            return
        if kind == "manual" and _URL.match(str(evidence.get("url", ""))):
            return
        raise PlannerError(
            "Para marcar como publicado hace falta evidencia: la respuesta real de la API de la "
            "plataforma, o la URL https de la publicación que hiciste por tu cuenta",
            "conflict",
        )

    # --- calendario -------------------------------------------------------------------------
    def calendar(self, project_id: str, start: date, days: int = 31) -> dict[str, Any]:
        end = start + timedelta(days=days)
        with self.db.transaction() as s:
            project = project_dict(self._project(s, project_id))
            rows = s.scalars(
                select(MediaContent).where(
                    MediaContent.project_id == project_id,
                    MediaContent.scheduled_at.is_not(None),
                )
            )
            items = [
                content_dict(r)
                for r in rows
                if r.scheduled_at and start <= r.scheduled_at.date() < end
            ]
        items.sort(key=lambda c: c["scheduled_at"])
        slots = suggest_slots(Frequency(**project["frequency"]), start, days)
        taken = {c["scheduled_at"][:10] for c in items}
        return {
            "from": start.isoformat(),
            "to": end.isoformat(),
            "items": items,
            "planned_frequency": project["frequency"],
            "suggested_free_slots": [x for x in slots if x[:10] not in taken],
            "warnings": _calendar_warnings(items, Frequency(**project["frequency"]), days),
        }


def suggest_slots(freq: Frequency, start: date, days: int) -> list[str]:
    """Huecos de publicación según la frecuencia (hora local del proyecto → UTC)."""
    tz = ZoneInfo(freq.timezone)
    hour, minute = (int(x) for x in freq.time.split(":"))
    weekdays = freq.weekdays or _spread(freq.per_week)
    out = []
    for i in range(days):
        day = start + timedelta(days=i)
        if day.weekday() in weekdays:
            local = datetime.combine(day, time(hour, minute), tzinfo=tz)
            out.append(local.astimezone(UTC).isoformat())
    return out


def _spread(per_week: int) -> list[int]:
    if per_week >= 7:
        return list(range(7))
    step = 7 / per_week
    return sorted({int(i * step) for i in range(per_week)})


def _calendar_warnings(items: list[dict[str, Any]], freq: Frequency, days: int) -> list[str]:
    out = []
    expected = round(freq.per_week * days / 7)
    if len(items) < expected:
        out.append(
            f"Hay {len(items)} piezas programadas para una frecuencia de {freq.per_week}/semana "
            f"(≈ {expected} en {days} días)"
        )
    by_day: dict[str, int] = {}
    for c in items:
        by_day[c["scheduled_at"][:10]] = by_day.get(c["scheduled_at"][:10], 0) + 1
    out += [f"{d}: {n} piezas el mismo día" for d, n in sorted(by_day.items()) if n > 2]
    late = [c["title"] for c in items if c["status"] in ("idea", "planning")][:5]
    if late:
        out.append(f"Programadas pero aún sin producir: {', '.join(late)}")
    return out
