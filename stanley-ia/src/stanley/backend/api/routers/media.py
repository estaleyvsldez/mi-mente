"""API de STANLEY MEDIA (Bloque 15): ``/api/v1/media``.

Permisos (SECURITY ENGINE, módulo ``media``):
- **READ:** consultar y analizar sin guardar (SEO, público, comprobar traducciones);
- **WRITE:** proyectos, contenidos, recursos, guiones, subtítulos, marca, métricas, ingresos;
- **EXECUTE:** procesar con ffmpeg, narrar, renderizar, miniaturas, reutilizar, publicar;
- **ADMIN:** ocultar originales.

Además, el motor exige un actor humano para:
- declarar derechos y licencias;
- verificar hechos;
- registrar publicaciones;
- borrar ingresos.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import Field, ValidationError

from stanley.backend.api.deps import Actor, State
from stanley.backend.api.responses import ok
from stanley.backend.errors import BackendError, ConflictError, DomainValidationError, NotFoundError
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.media import subtitles as subs
from stanley.media.brand import BrandIn
from stanley.media.engine import MediaEngine
from stanley.media.monetization import LedgerIn
from stanley.media.planner import CampaignIn, ContentIn, ProjectIn
from stanley.media.research import ClaimIn, SourceIn
from stanley.media.scripts import ScriptIn, to_markdown
from stanley.media.timeline import Timeline

router = APIRouter(prefix="/media", tags=["media"])
Data = ApiResponse[Any]


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


class UnavailableError(BackendError):
    code = "unavailable"
    http_status = 409


_ERRORS: dict[str, type[BackendError]] = {
    "not_found": NotFoundError,
    "denied": ForbiddenError,
    "conflict": ConflictError,
    "unavailable": UnavailableError,
    "invalid": DomainValidationError,
    "failed": DomainValidationError,
}


def _m(state: State) -> MediaEngine:
    engine = state.modules.get("media")
    assert isinstance(engine, MediaEngine)  # noqa: S101 - registrado al crear la app
    return engine


def _call(function: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return function(*args, **kwargs)
    except ValidationError as exc:
        raise DomainValidationError(str(exc)[:2000]) from exc
    except ValueError as exc:  # errores de los módulos de MEDIA (con su tipo)
        kind = getattr(exc, "kind", "invalid")
        raise _ERRORS.get(kind, DomainValidationError)(str(exc)) from exc


# --- modelos de entrada ---------------------------------------------------------------------------
class StatusIn(InputModel):
    to: str = Field(max_length=20)
    note: str = Field(default="", max_length=2000)
    evidence: dict[str, Any] | None = None


class GlossaryIn(InputModel):
    glossary: list[dict[str, str]] = Field(max_length=500)


class ImportFileIn(InputModel):
    path: str = Field(min_length=1, max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=30)
    rights: dict[str, Any] | None = None


class AssetUpdateIn(InputModel):
    tags: list[str] | None = Field(default=None, max_length=30)
    rights: dict[str, Any] | None = None


class HideIn(InputModel):
    confirm: str = Field(max_length=400)


class LinkIn(InputModel):
    content_id: str = Field(max_length=36)
    role: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,29}$")


class ProcessIn(InputModel):
    operation: str = Field(max_length=30)
    params: dict[str, Any] = Field(default_factory=dict)


class VerifyIn(InputModel):
    verification: str = Field(max_length=20)
    note: str = Field(default="", max_length=2000)


class AudienceIn(InputModel):
    comments: str = Field(default="", max_length=500_000)
    competitors_csv: str = Field(default="", max_length=2_000_000)


class SectionsIn(InputModel):
    sections: list[dict[str, Any]] = Field(min_length=1, max_length=100)


class NarrateIn(InputModel):
    voice: str = "slt"
    pause_s: float = Field(default=0.6, ge=0, le=3)
    rate: float = Field(default=1.0, ge=0.5, le=2)
    pitch: float = Field(default=1.0, ge=0.7, le=1.4)
    allow_language_mismatch: bool = False


class SubtitlesIn(InputModel):
    language: str = Field(pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    text: str = Field(default="", max_length=2_000_000)  # SRT o VTT
    cues: list[dict[str, Any]] | None = None


class FromNarrationIn(InputModel):
    narration_asset_id: str = Field(max_length=36)
    script_id: str = Field(max_length=36)


class CuesIn(InputModel):
    cues: list[dict[str, Any]] = Field(min_length=1, max_length=10_000)


class ExportIn(InputModel):
    format: str = Field(pattern=r"^(srt|vtt)$")


class TimelineIn(InputModel):
    timeline: Timeline
    note: str = Field(default="", max_length=2000)


class RenderIn(InputModel):
    preview: bool = False


def _one_variant() -> list[dict[str, Any]]:
    return [{}]


class ThumbnailsIn(InputModel):
    text: str = Field(min_length=1, max_length=200)
    variants: list[dict[str, Any]] = Field(default_factory=_one_variant, max_length=6)
    image_asset_id: str | None = Field(default=None, max_length=36)


class RepurposeIn(InputModel):
    video_asset_id: str = Field(max_length=36)
    targets: list[str] = Field(min_length=1, max_length=3)
    segments: list[dict[str, Any]] | None = Field(default=None, max_length=6)
    hashtags: list[str] = Field(default_factory=list, max_length=30)
    cta: str = Field(default="", max_length=200)
    mode: str = Field(default="blur", pattern=r"^(blur|cover|contain)$")


class SeoIn(InputModel):
    tags: list[str] = Field(default_factory=list, max_length=100)
    thumbnail_asset_id: str | None = Field(default=None, max_length=36)


class LanguageIn(InputModel):
    language: str = Field(pattern=r"^[a-z]{2}$")
    title: str = Field(default="", max_length=300)


class TranslationCheckIn(InputModel):
    source: str = Field(max_length=200_000)
    translated: str = Field(max_length=200_000)
    cues: list[dict[str, Any]] | None = None


class PostIn(InputModel):
    platform: str = Field(max_length=30)
    title: str = Field(default="", max_length=300)
    text: str = Field(default="", max_length=10_000)
    hashtags: list[str] = Field(default_factory=list, max_length=60)
    asset_ids: list[str] = Field(default_factory=list, max_length=20)


class ManualIn(InputModel):
    url: str = Field(pattern=r"^https://\S+$", max_length=1000)


# --- estado y proyectos ---------------------------------------------------------------------------
@router.get("/status", summary="Herramientas, proveedores y capacidades reales de este equipo")
def status(request: Request, state: State) -> Data:
    return ok(request, _m(state).status())


@router.get("/projects", summary="Proyectos multimedia")
def projects(request: Request, state: State) -> Data:
    return ok(request, _m(state).planner.projects())


@router.post("/projects", status_code=201, summary="Crear un proyecto multimedia")
def create_project(body: ProjectIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_m(state).create_project, body, actor=actor))


@router.get("/projects/{project_id}", summary="Proyecto con su contexto (memoria, marca, piezas)")
def project(project_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).project, project_id))


@router.put("/projects/{project_id}", summary="Actualizar un proyecto")
def update_project(project_id: str, body: ProjectIn, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).planner.update_project, project_id, body))


@router.put("/projects/{project_id}/glossary", summary="Glosario del proyecto (idiomas)")
def glossary(
    project_id: str, body: GlossaryIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(request, _call(_m(state).set_glossary, project_id, body.glossary, actor=actor))


@router.post("/projects/{project_id}/campaigns", status_code=201, summary="Crear una campaña")
def campaign(
    project_id: str, body: CampaignIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(request, _call(_m(state).add_campaign, project_id, body, actor=actor))


@router.get("/projects/{project_id}/calendar", summary="Calendario editorial")
def calendar(
    project_id: str,
    request: Request,
    state: State,
    start: date | None = None,
    days: Annotated[int, Query(ge=1, le=366)] = 31,
) -> Data:
    return ok(request, _call(_m(state).calendar, project_id, start, days))


@router.get("/projects/{project_id}/memory", summary="Contexto de producción (MEMORY)")
def memory(project_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).memory.context, project_id))


@router.get("/projects/{project_id}/jobs", summary="Trabajos de procesamiento recientes")
def jobs(project_id: str, request: Request, state: State) -> Data:
    return ok(request, _m(state).jobs(project_id))


# --- contenidos -----------------------------------------------------------------------------------
@router.post("/projects/{project_id}/contents", status_code=201, summary="Crear una pieza")
def add_content(
    project_id: str, body: ContentIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(request, _call(_m(state).add_content, project_id, body, actor=actor))


@router.get("/projects/{project_id}/contents", summary="Piezas del proyecto")
def contents(
    project_id: str,
    request: Request,
    state: State,
    status: Annotated[str | None, Query(max_length=20)] = None,
    platform: Annotated[str | None, Query(max_length=30)] = None,
) -> Data:
    return ok(request, _m(state).planner.contents(project_id, status=status, platform=platform))


@router.get("/contents/{content_id}", summary="Pieza con su historial, recursos y versiones")
def content(content_id: str, request: Request, state: State) -> Data:
    m = _m(state)
    data = _call(m.planner.content, content_id)
    return ok(
        request,
        data
        | {
            "assets": m.library.linked(content_id),
            "scripts": [
                {"id": s["id"], "version": s["version"], "origin": s["origin"]}
                for s in m.scripts(content_id)
            ],
            "subtitles": [
                {
                    "id": s["id"],
                    "language": s["language"],
                    "version": s["version"],
                    "origin": s["origin"],
                }
                for s in m.studio.subtitle_tracks(content_id)
            ],
            "timelines": [
                {"id": t["id"], "version": t["version"]} for t in m.studio.timelines(content_id)
            ],
            "posts": m.posts(content_id),
        },
    )


@router.put("/contents/{content_id}", summary="Actualizar una pieza")
def update_content(content_id: str, body: ContentIn, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).planner.update_content, content_id, body))


@router.post("/contents/{content_id}/status", summary="Cambiar el estado de una pieza")
def content_status(
    content_id: str, body: StatusIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request,
        _call(
            _m(state).transition,
            content_id,
            body.to,
            actor=actor,
            note=body.note,
            evidence=body.evidence,
        ),
    )


# --- marca ----------------------------------------------------------------------------------------
@router.get("/brands", summary="Identidades de marca")
def brands(request: Request, state: State) -> Data:
    from stanley.media.tools import toolbox

    return ok(request, _m(state).brands.list(toolbox().fonts))


@router.post("/brands", status_code=201, summary="Crear una identidad de marca")
def create_brand(
    body: BrandIn,
    request: Request,
    state: State,
    actor: Actor,
    project_id: Annotated[str | None, Query(max_length=36)] = None,
) -> Data:
    return ok(request, _call(_m(state).save_brand, body, actor=actor, project_id=project_id))


@router.put("/brands/{brand_id}", summary="Actualizar una identidad de marca")
def update_brand(
    brand_id: str,
    body: BrandIn,
    request: Request,
    state: State,
    actor: Actor,
    project_id: Annotated[str | None, Query(max_length=36)] = None,
) -> Data:
    return ok(
        request,
        _call(_m(state).save_brand, body, actor=actor, brand_id=brand_id, project_id=project_id),
    )


# --- biblioteca -----------------------------------------------------------------------------------
@router.post("/projects/{project_id}/assets", status_code=201, summary="Subir un recurso (cuerpo)")
async def upload(
    project_id: str,
    request: Request,
    state: State,
    actor: Actor,
    filename: Annotated[str, Query(min_length=1, max_length=300)],
    tags: Annotated[str, Query(max_length=500)] = "",
) -> Data:
    raw = await request.body()
    tag_list = [t for t in tags.split(",") if t.strip()]
    return ok(
        request, _call(_m(state).upload, project_id, filename, raw, actor=actor, tags=tag_list)
    )


@router.post(
    "/projects/{project_id}/assets/import-file",
    status_code=201,
    summary="Importar un archivo grande por su ruta (carpetas autorizadas)",
)
def import_file(
    project_id: str, body: ImportFileIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request,
        _call(
            _m(state).import_file,
            project_id,
            body.path,
            actor=actor,
            rights=body.rights,
            tags=body.tags,
        ),
    )


@router.get("/projects/{project_id}/assets", summary="Buscar recursos")
def assets(
    project_id: str,
    request: Request,
    state: State,
    kind: Annotated[str | None, Query(max_length=20)] = None,
    tag: Annotated[str | None, Query(max_length=60)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> Data:
    return ok(request, _m(state).library.search(project_id, kind=kind, tag=tag, text=q))


@router.get("/assets/{asset_id}", summary="Recurso con sus metadatos y derechos")
def asset(asset_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).library.get, asset_id))


@router.get("/assets/{asset_id}/file", summary="Archivo del recurso", response_model=None)
def asset_file(asset_id: str, state: State) -> FileResponse:
    info, path = _call(_m(state).library.path_of, asset_id)
    return FileResponse(
        path,
        media_type=info["mime"],
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'inline; filename="{path.name}"',
        },
    )


@router.get("/assets/{asset_id}/lineage", summary="Historial y versiones del recurso")
def lineage(asset_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).library.lineage, asset_id))


@router.put("/assets/{asset_id}", summary="Etiquetas y derechos (los derechos, solo una persona)")
def update_asset(
    asset_id: str, body: AssetUpdateIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request,
        _call(_m(state).update_asset, asset_id, actor=actor, tags=body.tags, rights=body.rights),
    )


@router.post("/assets/{asset_id}/hide", summary="Ocultar un recurso (el archivo se conserva)")
def hide_asset(asset_id: str, body: HideIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_m(state).hide_asset, asset_id, actor=actor, confirm=body.confirm))


@router.post("/assets/{asset_id}/link", summary="Relacionar un recurso con una pieza")
def link_asset(asset_id: str, body: LinkIn, request: Request, state: State) -> Data:
    m = _m(state)
    a, c = _call(m.library.get, asset_id), _call(m.planner.content, body.content_id)
    if a["project_id"] != c["project_id"]:
        raise DomainValidationError("El recurso y la pieza son de proyectos distintos")
    m.library.link(asset_id, body.content_id, body.role)
    return ok(request, {"linked": True})


@router.post(
    "/assets/{asset_id}/process", status_code=201, summary="Procesar con ffmpeg (derivado)"
)
def process(asset_id: str, body: ProcessIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(
        request, _call(_m(state).studio.process, asset_id, body.operation, body.params, actor=actor)
    )


@router.post("/assets/{asset_id}/silences", summary="Detectar silencios")
def silences(asset_id: str, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_m(state).studio.silences, asset_id, actor=actor))


# --- investigación --------------------------------------------------------------------------------
@router.post("/projects/{project_id}/sources", status_code=201, summary="Registrar una fuente")
def add_source(
    project_id: str, body: SourceIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(request, _call(_m(state).add_source, project_id, body, actor=actor))


@router.get("/projects/{project_id}/sources", summary="Fuentes del proyecto")
def sources(project_id: str, request: Request, state: State) -> Data:
    return ok(request, _m(state).research_db.sources(project_id))


@router.post("/projects/{project_id}/claims", status_code=201, summary="Registrar una afirmación")
def add_claim(project_id: str, body: ClaimIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_m(state).add_claim, project_id, body, actor=actor))


@router.post("/claims/{claim_id}/verify", summary="Verificar una afirmación (solo una persona)")
def verify(claim_id: str, body: VerifyIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(
        request,
        _call(_m(state).verify_claim, claim_id, body.verification, actor=actor, note=body.note),
    )


@router.get("/projects/{project_id}/research", summary="Informe de investigación")
def research(
    project_id: str,
    request: Request,
    state: State,
    topic: Annotated[str, Query(max_length=200)] = "",
) -> Data:
    return ok(request, _call(_m(state).research_report, project_id, topic))


@router.post("/projects/{project_id}/audience", summary="Preguntas del público y competidores")
def audience(project_id: str, body: AudienceIn, request: Request, state: State) -> Data:
    csv_bytes = body.competitors_csv.encode() if body.competitors_csv else None
    return ok(request, _call(_m(state).audience, project_id, body.comments, csv_bytes))


# --- guiones --------------------------------------------------------------------------------------
@router.post("/contents/{content_id}/scripts", status_code=201, summary="Escribir un guion")
def write_script(
    content_id: str, body: ScriptIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(request, _call(_m(state).write_script, content_id, body, actor=actor))


@router.get("/contents/{content_id}/scripts", summary="Versiones del guion")
def scripts(content_id: str, request: Request, state: State) -> Data:
    return ok(request, _m(state).scripts(content_id))


@router.get("/scripts/{script_id}", summary="Un guion")
def script(script_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).script, script_id))


@router.put("/scripts/{script_id}", summary="Editar (crea una versión nueva)")
def edit_script(
    script_id: str, body: SectionsIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(request, _call(_m(state).edit_script, script_id, body.sections, actor=actor))


@router.get(
    "/scripts/{script_id}/markdown", summary="Guion en Markdown", response_class=PlainTextResponse
)
def script_markdown(script_id: str, state: State) -> str:
    s = _call(_m(state).script, script_id)
    return to_markdown(
        s["meta"]
        | {
            "sections": s["sections"],
            "title": s["meta"].get("title", ""),
            "format_label": s["meta"].get("format_label", s["format"]),
            "tone": s["tone"],
            "target_seconds": s["target_seconds"],
            "estimated_seconds": s["meta"].get("estimated_seconds", 0),
        }
    )


@router.post("/scripts/{script_id}/narrate", status_code=201, summary="Narración con voz local")
def narrate(script_id: str, body: NarrateIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_m(state).studio.narrate, script_id, actor=actor, **body.model_dump()))


# --- subtítulos -----------------------------------------------------------------------------------
@router.post(
    "/contents/{content_id}/subtitles", status_code=201, summary="Importar o escribir subtítulos"
)
def add_subtitles(
    content_id: str, body: SubtitlesIn, request: Request, state: State, actor: Actor
) -> Data:
    cues = body.cues if body.cues is not None else _call(subs.parse, body.text)
    origin = "manual" if body.cues is not None else "importado"
    return ok(
        request,
        _call(
            _m(state).studio.save_subtitles,
            content_id,
            body.language,
            cues,
            origin=origin,
            actor=actor,
        ),
    )


@router.post(
    "/contents/{content_id}/subtitles/from-narration",
    status_code=201,
    summary="Subtítulos sincronizados con la narración real",
)
def from_narration(
    content_id: str, body: FromNarrationIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request,
        _call(
            _m(state).studio.subtitles_from_narration,
            content_id,
            body.narration_asset_id,
            body.script_id,
            actor=actor,
        ),
    )


@router.get("/subtitles/{subtitle_id}", summary="Pista de subtítulos con su legibilidad")
def subtitle(subtitle_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).studio.subtitle, subtitle_id))


@router.put("/subtitles/{subtitle_id}", summary="Corrección manual (versión nueva)")
def edit_subtitles(
    subtitle_id: str, body: CuesIn, request: Request, state: State, actor: Actor
) -> Data:
    m = _m(state)
    track = _call(m.studio.subtitle, subtitle_id)
    return ok(
        request,
        _call(
            m.studio.save_subtitles,
            track["content_id"],
            track["language"],
            body.cues,
            origin="manual",
            actor=actor,
        ),
    )


@router.post("/subtitles/{subtitle_id}/export", status_code=201, summary="Exportar SRT o VTT")
def export_subtitles(
    subtitle_id: str, body: ExportIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request, _call(_m(state).studio.export_subtitles, subtitle_id, body.format, actor=actor)
    )


# --- edición --------------------------------------------------------------------------------------
@router.post(
    "/contents/{content_id}/timelines", status_code=201, summary="Guardar la línea de tiempo"
)
def save_timeline(
    content_id: str, body: TimelineIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request,
        _call(
            _m(state).studio.save_timeline, content_id, body.timeline, actor=actor, note=body.note
        ),
    )


@router.get("/timelines/{timeline_id}", summary="Una versión de la línea de tiempo")
def timeline(timeline_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_m(state).studio.timeline, timeline_id))


@router.post(
    "/timelines/{timeline_id}/render", status_code=201, summary="Renderizar (o vista previa)"
)
def render(timeline_id: str, body: RenderIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(
        request, _call(_m(state).studio.render, timeline_id, actor=actor, preview=body.preview)
    )


@router.post("/contents/{content_id}/thumbnails", status_code=201, summary="Componer miniaturas")
def thumbnails(
    content_id: str, body: ThumbnailsIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request,
        _call(
            _m(state).studio.thumbnails,
            content_id,
            actor=actor,
            text=body.text,
            variants=body.variants,
            image_asset_id=body.image_asset_id,
        ),
    )


@router.post(
    "/contents/{content_id}/repurpose", status_code=201, summary="Reutilizar en otros formatos"
)
def repurpose(
    content_id: str, body: RepurposeIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request, _call(_m(state).studio.repurpose, content_id, actor=actor, **body.model_dump())
    )


@router.post("/contents/{content_id}/carousel", status_code=201, summary="Carrusel desde el guion")
def carousel(content_id: str, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_m(state).studio.carousel, content_id, actor=actor))


# --- SEO e idiomas --------------------------------------------------------------------------------
@router.post("/contents/{content_id}/seo", summary="Comprobaciones SEO medibles")
def seo(content_id: str, body: SeoIn, request: Request, state: State) -> Data:
    return ok(
        request,
        _call(
            _m(state).seo_report,
            content_id,
            tags=body.tags,
            thumbnail_asset_id=body.thumbnail_asset_id,
        ),
    )


@router.post("/contents/{content_id}/languages", status_code=201, summary="Versión en otro idioma")
def language(
    content_id: str, body: LanguageIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request,
        _call(
            _m(state).language_version,
            content_id,
            body.language,
            actor=actor,
            translated_title=body.title,
        ),
    )


@router.post("/projects/{project_id}/translation/check", summary="Comprobar una traducción")
def translation_check(
    project_id: str, body: TranslationCheckIn, request: Request, state: State
) -> Data:
    return ok(
        request,
        _call(_m(state).check_translation, project_id, body.source, body.translated, body.cues),
    )


# --- redes ----------------------------------------------------------------------------------------
@router.post("/contents/{content_id}/posts", status_code=201, summary="Preparar una publicación")
def prepare_post(
    content_id: str, body: PostIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(
        request,
        _call(
            _m(state).prepare_post,
            content_id,
            body.platform,
            actor=actor,
            title=body.title,
            text=body.text,
            hashtags=body.hashtags,
            asset_ids=body.asset_ids,
        ),
    )


@router.post("/posts/{post_id}/publish", summary="Publicar por API (no disponible: lo dice)")
def publish(post_id: str, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_m(state).publish, post_id, actor=actor))


@router.post("/posts/{post_id}/manual", summary="Registrar una publicación hecha a mano (URL)")
def manual(post_id: str, body: ManualIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_m(state).register_manual_publication, post_id, body.url, actor=actor))


# --- analítica y monetización ---------------------------------------------------------------------
@router.post("/projects/{project_id}/metrics", status_code=201, summary="Importar métricas (CSV)")
async def import_metrics(
    project_id: str,
    request: Request,
    state: State,
    actor: Actor,
    platform: Annotated[str, Query(max_length=30)] = "youtube",
    file_name: Annotated[str, Query(max_length=300)] = "",
) -> Data:
    raw = await request.body()
    return ok(
        request,
        _call(
            _m(state).import_metrics,
            project_id,
            raw,
            platform=platform,
            file_name=file_name,
            actor=actor,
        ),
    )


@router.get("/projects/{project_id}/analytics", summary="Análisis de las métricas importadas")
def analytics(
    project_id: str,
    request: Request,
    state: State,
    platform: Annotated[str | None, Query(max_length=30)] = None,
) -> Data:
    return ok(request, _call(_m(state).analytics, project_id, platform))


@router.post(
    "/projects/{project_id}/ledger", status_code=201, summary="Registrar un ingreso o gasto"
)
def add_ledger(
    project_id: str, body: LedgerIn, request: Request, state: State, actor: Actor
) -> Data:
    return ok(request, _call(_m(state).add_ledger, project_id, body, actor=actor))


@router.get("/projects/{project_id}/ledger", summary="Ingresos y gastos")
def ledger(project_id: str, request: Request, state: State) -> Data:
    return ok(request, _m(state).ledger(project_id))


@router.delete("/ledger/{entry_id}", summary="Borrar un movimiento (solo una persona)")
def delete_ledger(entry_id: str, request: Request, state: State, actor: Actor) -> Data:
    _call(_m(state).delete_ledger, entry_id, actor=actor)
    return ok(request, {"deleted": entry_id})


@router.get("/projects/{project_id}/monetization", summary="Rendimiento económico y requisitos")
def monetization(
    project_id: str,
    request: Request,
    state: State,
    subscribers: Annotated[float | None, Query(ge=0)] = None,
    public_uploads_90d: Annotated[float | None, Query(ge=0)] = None,
    watch_hours_365d: Annotated[float | None, Query(ge=0)] = None,
    shorts_views_90d: Annotated[float | None, Query(ge=0)] = None,
) -> Data:
    known = {
        "subscribers": subscribers,
        "public_uploads_90d": public_uploads_90d,
        "watch_hours_365d": watch_hours_365d,
        "shorts_views_90d": shorts_views_90d,
    }
    return ok(request, _call(_m(state).monetization, project_id, known))
