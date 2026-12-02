"""MediaEngine: el estudio multimedia de STANLEY (Bloque 15).

Orquesta:
- planificación, marca, biblioteca, investigación y guiones;
- SEO, idiomas, redes, analítica y monetización;
- procesamiento real con ffmpeg (``studio.py``), siempre a través del COMPUTER ENGINE.

Implementa el contrato ``MediaService`` (``research``) y ``MediaStudio`` (``studio_summary``),
que usa CORE.

Reglas:
- solo una persona hace las acciones con consecuencias:
  - ocultar originales;
  - declarar licencias o consentimientos;
  - registrar publicaciones;
  - borrar ingresos;
- todo lo que cambia algo queda en la auditoría;
- lo que depende de proveedores no conectados se declara pendiente. Nunca se simula.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select

from stanley import __version__
from stanley.backend.db import Database
from stanley.backend.db.models import (
    MediaContent,
    MediaLedgerEntry,
    MediaMetric,
    MediaPost,
    MediaProject,
    MediaScript,
    MediaSubtitle,
    Project,
)
from stanley.computer import ComputerEngine
from stanley.contracts import Report
from stanley.kernel import AuditLog
from stanley.kernel.actors import is_human
from stanley.media import analytics as analytics_mod
from stanley.media import monetization as money
from stanley.media import multilang, seo, social
from stanley.media.assets import AssetLibrary
from stanley.media.brand import BrandIn, Brands
from stanley.media.memory import MediaMemory
from stanley.media.planner import CampaignIn, ContentIn, Planner, ProjectIn
from stanley.media.providers import VOICE_RIGHTS
from stanley.media.providers import status as providers_status
from stanley.media.research import (
    ClaimIn,
    Research,
    SourceIn,
    audience_questions,
    competitor_analysis,
    opportunities,
    parse_competitor_csv,
)
from stanley.media.runner import MediaRunner
from stanley.media.scripts import ScriptIn, build, to_markdown
from stanley.media.tools import toolbox
from stanley.memory import MemoryEngine
from stanley.router import ModelRouter

logger = logging.getLogger("stanley.media")


class MediaError(ValueError):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind


class MediaEngine:
    def __init__(
        self,
        db: Database,
        *,
        computer: ComputerEngine,
        memory: MemoryEngine | None = None,
        router: ModelRouter | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self.db = db
        self.computer = computer
        self.router = router
        self.audit = audit
        self.root = computer.workspace / "media"
        self.planner = Planner(db)
        self.library = AssetLibrary(db, self.root)
        self.brands = Brands(db)
        self.research_db = Research(db)
        self.memory = MediaMemory(memory, self._memory_project)
        from stanley.media.studio import Studio  # import diferido: el estudio usa el motor

        self.studio = Studio(self)

    # --- utilidades -------------------------------------------------------------------------
    @staticmethod
    def human(actor: str) -> None:
        if not is_human(actor):
            raise MediaError("Solo una persona puede hacer esto (una IA o un agente no)", "denied")

    def log(self, event: str, actor: str, data: dict[str, Any]) -> None:
        if self.audit is not None:
            self.audit.append(f"media.{event}", actor, data)

    def runner(self, actor: str) -> MediaRunner:
        if not toolbox().available:
            raise MediaError(
                "ffmpeg y ffprobe no están instalados en este equipo: el procesamiento "
                "multimedia no está disponible (ver /media/status)",
                "unavailable",
            )
        return MediaRunner(self.computer, actor)

    def _memory_project(self, media_project_id: str, create: bool) -> str | None:
        """Proyecto de MEMORY que ancla los recuerdos de un proyecto multimedia."""
        existing = self.planner.memory_project_of(media_project_id)
        if existing or not create:
            return existing
        media = self.planner.project(media_project_id)
        with self.db.transaction() as s:
            slug = f"media-{media['slug']}"[:80]
            row = s.scalars(select(Project).where(Project.slug == slug)).first()
            if row is None:
                row = Project(
                    slug=slug,
                    name=f"MEDIA · {media['name']}"[:200],
                    description="STANLEY MEDIA: memoria de producción del proyecto",
                )
                s.add(row)
                s.flush()
            memory_id = row.id
        self.planner.set_memory_project(media_project_id, memory_id)
        return memory_id

    def remember(self, project_id: str, kind: str, title: str, body: str, **refs: Any) -> None:
        self.memory.remember(project_id, kind, title, body, refs)

    # --- estado -----------------------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        box = toolbox()
        return {
            "version": __version__,
            "tools": box.describe(),
            "providers": providers_status(box),
            "text_model": self._text_model(),
            "voice_rights": VOICE_RIGHTS,
            "notes": [
                "La edición, el audio, los subtítulos y las miniaturas se procesan en local con "
                "ffmpeg (si está instalado)",
                "No hay proveedores externos de imagen, voz, transcripción, vídeo por IA ni "
                "redes sociales conectados: esas funciones están pendientes",
                "Nada se marca como publicado sin la respuesta real de la plataforma o la URL de "
                "una publicación hecha por la persona",
            ],
        }

    def _text_model(self) -> dict[str, Any]:
        if self.router is None:
            return {"available": False, "note": "MODEL ROUTER no disponible"}
        models = self.router.available_models()
        caps = self.router.capabilities()
        writing = bool(models) and bool({"writing", "general"} & caps)
        return {
            "available": writing,
            "note": "Escritura y traducción con IA disponibles"
            if writing
            else "Sin modelo de texto conectado: guiones por plantilla y traducción manual",
        }

    # --- proyectos, campañas y contenidos ---------------------------------------------------
    def create_project(self, data: ProjectIn, *, actor: str) -> dict[str, Any]:
        project = self.planner.create_project(data, owner=actor)
        self.library.project_dir(project["id"])
        self.log("project.create", actor, {"project": project["id"], "name": project["name"]})
        self.remember(
            project["id"],
            "proyecto",
            f"Proyecto multimedia: {project['name']}",
            f"{project['description']}\nObjetivos: {', '.join(project['goals']) or '—'}\n"
            f"Plataformas: {', '.join(project['platforms']) or '—'}\n"
            f"Frecuencia: {project['frequency']}",
            project=project["id"],
        )
        return project

    def project(self, project_id: str) -> dict[str, Any]:
        """Proyecto con su contexto: memoria, marca, contenidos y recursos."""
        project = self.planner.project(project_id)
        fonts = toolbox().fonts
        return project | {
            "brand": self.brands.get(project["brand_id"], fonts) if project["brand_id"] else None,
            "contents": self.planner.contents(project_id),
            "campaigns": self.planner.campaigns(project_id),
            "assets": len(self.library.search(project_id)),
            "context": self.memory.context(project_id),
        }

    def add_content(self, project_id: str, data: ContentIn, *, actor: str) -> dict[str, Any]:
        content = self.planner.add_content(project_id, data, actor=actor)
        self.log("content.create", actor, {"content": content["id"], "title": content["title"]})
        return content

    def transition(
        self,
        content_id: str,
        to: str,
        *,
        actor: str,
        note: str = "",
        evidence: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if to == "published":
            self.human(actor)
        content = self.planner.transition(content_id, to, actor=actor, note=note, evidence=evidence)
        self.log("content.status", actor, {"content": content_id, "to": to})
        if to in ("published", "failed"):
            kind = "publicacion" if to == "published" else "decision"
            self.remember(
                content["project_id"],
                kind,
                f"{'Publicado' if to == 'published' else 'Fallido'}: {content['title']}",
                note or str(evidence or ""),
                content=content_id,
            )
        return content

    def add_campaign(self, project_id: str, data: CampaignIn, *, actor: str) -> dict[str, Any]:
        campaign = self.planner.add_campaign(project_id, data)
        self.log("campaign.create", actor, {"campaign": campaign["id"]})
        self.remember(project_id, "campana", f"Campaña: {data.name}", data.objective)
        return campaign

    def calendar(
        self, project_id: str, start: date | None = None, days: int = 31
    ) -> dict[str, Any]:
        return self.planner.calendar(project_id, start or date.today(), days)

    # --- marca ------------------------------------------------------------------------------
    def save_brand(
        self,
        data: BrandIn,
        *,
        actor: str,
        brand_id: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        if data.logo_asset_id:
            logo = self.library.get(data.logo_asset_id)
            if logo["kind"] != "image":
                raise MediaError("El logotipo debe ser una imagen de la biblioteca")
        brand = self.brands.save(data, owner=actor, brand_id=brand_id, fonts=toolbox().fonts)
        if project_id:
            with self.db.transaction() as s:
                row = s.get(MediaProject, project_id)
                if row is None:
                    raise MediaError("Proyecto inexistente", "not_found")
                row.brand_id = brand["id"]
            self.remember(
                project_id,
                "identidad",
                f"Identidad de marca: {brand['name']}",
                f"Paleta {brand['palette']}; tipografías {brand['fonts']}; estilo: "
                f"{brand['visual_style']}; voz: {brand['voice']}",
            )
        self.log("brand.save", actor, {"brand": brand["id"]})
        return brand

    def brand_of(self, project_id: str) -> dict[str, Any] | None:
        project = self.planner.project(project_id)
        if not project["brand_id"]:
            return None
        return self.brands.get(project["brand_id"], toolbox().fonts)

    # --- biblioteca -------------------------------------------------------------------------
    def upload(
        self,
        project_id: str,
        filename: str,
        data: bytes,
        *,
        actor: str,
        rights: dict[str, Any] | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        if rights and (
            rights.get("license") not in (None, "", "desconocida") or rights.get("consent")
        ):
            self.human(actor)  # declarar derechos es una afirmación de una persona
        asset = self.library.add_upload(
            project_id, filename, data, self.runner(actor), actor=actor, rights=rights, tags=tags
        )
        self.log(
            "asset.upload",
            actor,
            {"asset": asset["id"], "sha256": asset["sha256"], "kind": asset["kind"]},
        )
        return asset

    def import_file(
        self,
        project_id: str,
        path: str,
        *,
        actor: str,
        rights: dict[str, Any] | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        """Importa un archivo del equipo por su ruta (solo carpetas autorizadas del ordenador)."""
        if rights and (
            rights.get("license") not in (None, "", "desconocida") or rights.get("consent")
        ):
            self.human(actor)
        from stanley.computer.errors import ActionError

        try:
            source = self.computer.files.resolve(path)
        except ActionError as exc:
            raise MediaError(str(exc), "denied") from exc
        if not source.is_file():
            raise MediaError(f"No existe el archivo: {path}", "not_found")
        asset = self.library.add_path(
            project_id, source, self.runner(actor), actor=actor, rights=rights, tags=tags
        )
        self.log("asset.import", actor, {"asset": asset["id"], "sha256": asset["sha256"]})
        return asset

    def jobs(self, project_id: str, limit: int = 50) -> list[dict[str, Any]]:
        from stanley.backend.db.models import MediaJob

        with self.db.transaction() as s:
            rows = s.scalars(
                select(MediaJob)
                .where(MediaJob.project_id == project_id)
                .order_by(MediaJob.created_at.desc())
                .limit(limit)
            )
            return [
                {
                    "id": j.id,
                    "operation": j.operation,
                    "status": j.status,
                    "error": j.error,
                    "duration_s": j.duration_s,
                    "output_asset_id": j.output_asset_id,
                    "computer_task_id": j.computer_task_id,
                    "command": j.command,
                    "created_at": j.created_at.isoformat(),
                }
                for j in rows
            ]

    def update_asset(
        self,
        asset_id: str,
        *,
        actor: str,
        tags: list[str] | None = None,
        rights: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if rights is not None:
            self.human(actor)
        asset = self.library.update(asset_id, tags=tags, rights=rights)
        self.log("asset.update", actor, {"asset": asset_id, "rights": rights is not None})
        return asset

    def hide_asset(self, asset_id: str, *, actor: str, confirm: str) -> dict[str, Any]:
        self.human(actor)
        asset = self.library.get(asset_id)
        if confirm != f"OCULTAR {asset['name']}":
            raise MediaError(
                f"Confirma escribiendo exactamente: OCULTAR {asset['name']} (el archivo se "
                "conserva en el disco)",
                "conflict",
            )
        hidden = self.library.hide(asset_id)
        self.log("asset.hide", actor, {"asset": asset_id, "sha256": asset["sha256"]})
        return hidden

    def project_assets(self, project_id: str) -> dict[str, dict[str, Any]]:
        return {a["id"]: a for a in self.library.search(project_id)}

    # --- investigación ----------------------------------------------------------------------
    def add_source(self, project_id: str, data: SourceIn, *, actor: str) -> dict[str, Any]:
        self.planner.project(project_id)
        source = self.research_db.add_source(project_id, data, actor=actor)
        self.log("research.source", actor, {"source": source["id"]})
        return source

    def add_claim(self, project_id: str, data: ClaimIn, *, actor: str) -> dict[str, Any]:
        claim = self.research_db.add_claim(project_id, data)
        self.log("research.claim", actor, {"claim": claim["id"], "kind": claim["kind"]})
        return claim

    def verify_claim(
        self, claim_id: str, verification: str, *, actor: str, note: str = ""
    ) -> dict[str, Any]:
        self.human(actor)
        claim = self.research_db.verify_claim(claim_id, verification, note)
        self.log("research.verify", actor, {"claim": claim_id, "verification": verification})
        return claim

    def research_report(self, project_id: str, topic: str = "") -> dict[str, Any]:
        return self.research_db.report(project_id, topic)

    def audience(
        self, project_id: str, comments: str, competitors_csv: bytes | None
    ) -> dict[str, Any]:
        questions = audience_questions(comments)
        competitors = competitor_analysis(
            parse_competitor_csv(competitors_csv) if competitors_csv else []
        )
        own = [c["title"] for c in self.planner.contents(project_id)]
        return {
            "questions": questions,
            "competitors": competitors,
            "opportunities": opportunities(questions, own, competitors),
            "trends": "Pendiente: requiere YouTube Data API o Google Trends",
        }

    # --- guiones ----------------------------------------------------------------------------
    def write_script(self, content_id: str, data: ScriptIn, *, actor: str) -> dict[str, Any]:
        content = self.planner.content(content_id)
        project_id = content["project_id"]
        brand = self.brand_of(project_id)
        if not data.cta and brand and brand["voice"].get("cta"):
            data = data.model_copy(update={"cta": brand["voice"]["cta"]})
        facts = {
            c["id"]: c
            | {
                "source": next(
                    (s for s in self.research_db.sources(project_id) if s["id"] == c["source_id"]),
                    None,
                )
            }
            for c in self.research_db.claims(project_id)
            if c["kind"] == "fact"
        }
        script = build(data, facts)
        if brand:
            avoid = [
                w
                for w in brand["voice"].get("avoid", [])
                if w.lower() in to_markdown(script).lower()
            ]
            if avoid:
                script["warnings"].append(f"Contiene palabras que la marca evita: {avoid}")
        context = self.memory.context(project_id, limit=10)
        saved = self._save_script(content_id, script, data, origin="template", actor=actor)
        self.log("script.write", actor, {"content": content_id, "version": saved["version"]})
        self.remember(
            project_id,
            "guion",
            f"Guion v{saved['version']}: {content['title']}",
            to_markdown(script)[:4000],
            content=content_id,
            script=saved["id"],
        )
        return saved | {"context_used": [m["title"] for m in context["memories"]]}

    def _save_script(
        self,
        content_id: str,
        script: dict[str, Any],
        data: ScriptIn | None,
        *,
        origin: str,
        actor: str,
    ) -> dict[str, Any]:
        with self.db.transaction() as s:
            last = s.scalars(
                select(MediaScript.version)
                .where(MediaScript.content_id == content_id)
                .order_by(MediaScript.version.desc())
            ).first()
            row = MediaScript(
                content_id=content_id,
                version=(last or 0) + 1,
                format=script["format"],
                language=script["language"],
                tone=script["tone"],
                target_seconds=script["target_seconds"],
                sections=script["sections"],
                origin=origin,
                meta={k: v for k, v in script.items() if k != "sections"}
                | ({"input": data.model_dump()} if data else {}),
                created_by=actor,
            )
            s.add(row)
            s.flush()
            return _script_dict(row)

    def edit_script(
        self, script_id: str, sections: list[dict[str, Any]], *, actor: str
    ) -> dict[str, Any]:
        """Edición manual: una versión nueva con las secciones corregidas por la persona."""
        current = self.script(script_id)
        cleaned: list[dict[str, Any]] = []
        wpm = int(current["meta"].get("wpm") or 150)
        from stanley.media.scripts import words

        for i, s in enumerate(sections, 1):
            text = str(s.get("text", ""))[:20_000]
            cleaned.append(
                {
                    "id": f"s{i}",
                    "type": str(s.get("type", "section"))[:20],
                    "heading": str(s.get("heading", ""))[:200],
                    "text": text,
                    "words": words(text),
                    "seconds_est": round(words(text) * 60 / wpm, 1),
                    "visual_notes": str(s.get("visual_notes", ""))[:1000],
                }
            )
        script = current["meta"] | {
            "format": current["format"],
            "language": current["language"],
            "tone": current["tone"],
            "target_seconds": current["target_seconds"],
            "sections": cleaned,
            "estimated_seconds": round(sum(c["seconds_est"] for c in cleaned), 1),
        }
        saved = self._save_script(current["content_id"], script, None, origin="manual", actor=actor)
        self.log("script.edit", actor, {"script": saved["id"], "version": saved["version"]})
        return saved

    def script(self, script_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = s.get(MediaScript, script_id)
            if row is None:
                raise MediaError("Guion inexistente", "not_found")
            return _script_dict(row)

    def scripts(self, content_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(
                select(MediaScript)
                .where(MediaScript.content_id == content_id)
                .order_by(MediaScript.version)
            )
            return [_script_dict(r) for r in rows]

    def latest_script(self, content_id: str) -> dict[str, Any] | None:
        versions = self.scripts(content_id)
        return versions[-1] if versions else None

    # --- SEO e idiomas ----------------------------------------------------------------------
    def seo_report(
        self, content_id: str, *, tags: list[str], thumbnail_asset_id: str | None = None
    ) -> dict[str, Any]:
        content = self.planner.content(content_id)
        platform, keywords = content["platform"], content["keywords"]
        video = next((a for a in self.library.linked(content_id) if a["kind"] == "video"), None)
        duration = (video or {}).get("meta", {}).get("duration_s")
        checks = seo.title_checks(content["title"], keywords, platform)
        checks += seo.description_checks(content["description"], keywords, platform, duration)
        checks += seo.tag_checks(tags, platform)
        if thumbnail_asset_id:
            thumb = self.library.get(thumbnail_asset_id)
            op = thumb.get("operation") or {}
            colors = (op["text_color"], op["background"]) if op.get("text_color") else None
            checks += seo.thumbnail_checks(
                thumb["meta"], thumb["size"], platform, text=op.get("text", ""), colors=colors
            )
        script = self.latest_script(content_id)
        if script:
            checks += seo.structure_checks(script["sections"], keywords)
        return seo.summary(checks)

    def set_glossary(
        self, project_id: str, glossary: list[dict[str, str]], *, actor: str
    ) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = s.get(MediaProject, project_id)
            if row is None:
                raise MediaError("Proyecto inexistente", "not_found")
            row.glossary = [
                {
                    "term": str(g.get("term", ""))[:100],
                    "translation": str(g.get("translation", ""))[:100],
                }
                for g in glossary
                if g.get("term")
            ]
            result = list(row.glossary)
        self.log("glossary.save", actor, {"project": project_id, "terms": len(result)})
        return {"glossary": result}

    def language_version(
        self, content_id: str, language: str, *, actor: str, translated_title: str = ""
    ) -> dict[str, Any]:
        """Pieza hija en otro idioma, con los puntos que hay que adaptar del guion original."""
        if language not in multilang.LANGUAGES:
            raise MediaError(f"Idioma no admitido. Opciones: {sorted(multilang.LANGUAGES)}")
        source = self.planner.content(content_id)
        if language == source["language"]:
            raise MediaError("Esa es ya la lengua del contenido original")
        child = self.planner.add_content(
            source["project_id"],
            ContentIn(
                title=translated_title or f"[{language}] {source['title']}",
                description="",
                platform=source["platform"],
                format=source["format"],
                language=language,
                parent_id=content_id,
                objective=source["objective"],
            ),
            actor=actor,
        )
        script = self.latest_script(content_id)
        text = "\n".join(s["text"] for s in (script or {}).get("sections", []))
        return {
            "content": child,
            "adaptation_points": multilang.adaptation_points(text, source["language"]),
            "translation": multilang.translation_status(self._text_model()["available"]),
        }

    def check_translation(
        self, project_id: str, source_text: str, translated: str, cues: list[dict[str, Any]] | None
    ) -> dict[str, Any]:
        glossary = self.planner.project(project_id)["glossary"]
        return {
            "glossary_problems": multilang.glossary_check(translated, glossary, source_text),
            "length_ratio": multilang.length_ratio(source_text, translated),
            "subtitles": multilang.subtitle_readability(cues) if cues else None,
        }

    # --- redes sociales ---------------------------------------------------------------------
    def prepare_post(
        self,
        content_id: str,
        platform: str,
        *,
        actor: str,
        title: str,
        text: str,
        hashtags: list[str],
        asset_ids: list[str],
    ) -> dict[str, Any]:
        content = self.planner.content(content_id)
        tags = social.normalize_hashtags(hashtags)
        assets = [self.library.get(a) for a in asset_ids]
        if any(a["project_id"] != content["project_id"] for a in assets):
            raise MediaError("Todos los archivos deben ser del mismo proyecto")
        video = next((a for a in assets if a["kind"] == "video"), None)
        thumb = next((a for a in assets if a["kind"] == "image"), None)
        checks = social.check_package(
            platform,
            title=title,
            text=text,
            hashtags=tags,
            video=video,
            thumbnail=thumb,
            assets=assets,
        )
        files = [self.library.path_of(a["id"]) for a in assets]
        folder = social.export_package(
            self.library.project_dir(content["project_id"]),
            content,
            platform,
            title=title,
            text=text,
            hashtags=tags,
            files=files,
            checks=checks,
        )
        with self.db.transaction() as s:
            row = MediaPost(
                content_id=content_id,
                platform=platform,
                status="prepared",
                text={"title": title, "text": text, "export_folder": folder},
                hashtags=tags,
                asset_ids=asset_ids,
                checks=checks,
                created_by=actor,
            )
            s.add(row)
            s.flush()
            post = _post_dict(row)
        self.log("post.prepare", actor, {"post": post["id"], "platform": platform})
        return post | {"publishing": social.publish_status(platform)}

    def publish(self, post_id: str, *, actor: str) -> dict[str, Any]:
        self.human(actor)
        post = self.post(post_id)
        state = social.publish_status(post["platform"])
        self.log("post.publish_refused", actor, {"post": post_id, "reason": "sin adaptador"})
        raise MediaError(state["note"], "unavailable")

    def register_manual_publication(self, post_id: str, url: str, *, actor: str) -> dict[str, Any]:
        """La persona publicó por su cuenta y aporta la URL: se registra como evidencia."""
        self.human(actor)
        post = self.post(post_id)
        evidence = {"kind": "manual", "url": url, "platform": post["platform"], "post": post_id}
        content = self.planner.content(post["content_id"])
        if content["status"] != "published":
            self.transition(post["content_id"], "published", actor=actor, evidence=evidence)
        with self.db.transaction() as s:
            row = s.get(MediaPost, post_id)
            assert row is not None  # noqa: S101 - comprobado arriba
            row.status = "published"
            row.api_response = {"manual": True, "url": url}
            post = _post_dict(row)
        self.log("post.manual", actor, {"post": post_id, "url": url})
        return post

    def post(self, post_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = s.get(MediaPost, post_id)
            if row is None:
                raise MediaError("Publicación inexistente", "not_found")
            return _post_dict(row)

    def posts(self, content_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(select(MediaPost).where(MediaPost.content_id == content_id))
            return [_post_dict(r) for r in rows]

    # --- analítica --------------------------------------------------------------------------
    def import_metrics(
        self, project_id: str, raw: bytes, *, platform: str, file_name: str, actor: str
    ) -> dict[str, Any]:
        self.planner.project(project_id)
        parsed = analytics_mod.parse_export(raw)
        titles = {c["title"].lower(): c["id"] for c in self.planner.contents(project_id)}
        with self.db.transaction() as s:
            for r in parsed["rows"]:
                s.execute(
                    delete(MediaMetric).where(
                        MediaMetric.project_id == project_id,
                        MediaMetric.platform == platform,
                        MediaMetric.external_id == r["external_id"][:200],
                        MediaMetric.date == r["date"],
                    )
                )
                s.add(
                    MediaMetric(
                        project_id=project_id,
                        platform=platform,
                        content_id=titles.get(r["title"].lower()),
                        external_id=r["external_id"][:200],
                        title=r["title"][:300],
                        date=r["date"],
                        published_at=r["published_at"][:30],
                        values=r["values"],
                        source_file=file_name[:300],
                        source_sha256=parsed["sha256"],
                    )
                )
        result = {
            "rows": len(parsed["rows"]),
            "columns": parsed["columns"],
            "skipped_total_rows": parsed["skipped_total_rows"],
            "sha256": parsed["sha256"],
        }
        self.log("metrics.import", actor, {"project": project_id} | result)
        summary = self.analytics(project_id, platform)
        self.remember(
            project_id,
            "resultado",
            f"Métricas importadas ({platform})",
            f"{result['rows']} filas de {file_name}. Mejores: {summary.get('top_by_views')}",
            sha256=parsed["sha256"],
        )
        return result

    def analytics(self, project_id: str, platform: str | None = None) -> dict[str, Any]:
        with self.db.transaction() as s:
            query = select(MediaMetric).where(MediaMetric.project_id == project_id)
            if platform:
                query = query.where(MediaMetric.platform == platform)
            rows = [
                {
                    "external_id": m.external_id,
                    "title": m.title,
                    "date": m.date,
                    "published_at": m.published_at,
                    "values": m.values,
                }
                for m in s.scalars(query)
            ]
        return analytics_mod.analyze(rows) | {"pending": "Lectura automática por API: pendiente"}

    # --- monetización -----------------------------------------------------------------------
    def add_ledger(self, project_id: str, data: money.LedgerIn, *, actor: str) -> dict[str, Any]:
        self.planner.project(project_id)
        with self.db.transaction() as s:
            row = MediaLedgerEntry(project_id=project_id, created_by=actor, **data.model_dump())
            s.add(row)
            s.flush()
            entry = _ledger_dict(row)
        self.log(
            "ledger.add",
            actor,
            {
                "entry": entry["id"],
                "kind": data.kind,
                "amount": data.amount,
                "currency": data.currency,
            },
        )
        return entry

    def ledger(self, project_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(
                select(MediaLedgerEntry)
                .where(MediaLedgerEntry.project_id == project_id)
                .order_by(MediaLedgerEntry.date)
            )
            return [_ledger_dict(r) for r in rows]

    def delete_ledger(self, entry_id: str, *, actor: str) -> None:
        self.human(actor)
        with self.db.transaction() as s:
            row = s.get(MediaLedgerEntry, entry_id)
            if row is None:
                raise MediaError("Movimiento inexistente", "not_found")
            s.delete(row)
        self.log("ledger.delete", actor, {"entry": entry_id})

    def monetization(self, project_id: str, known: dict[str, float | None]) -> dict[str, Any]:
        entries = self.ledger(project_id)
        values = dict(known)
        if values.get("watch_hours_365d") is None:
            values["watch_hours_365d"] = self._watch_hours_365d(project_id)
        return {
            "summary": money.summarize(entries),
            "sources": money.SOURCES,
            "youtube_requirements": money.youtube_progress(values),
            "note": "No se garantizan ingresos; los importes son los registrados",
        }

    def _watch_hours_365d(self, project_id: str) -> float | None:
        cutoff = date.fromordinal(date.today().toordinal() - 365).isoformat()
        with self.db.transaction() as s:
            rows = s.scalars(
                select(MediaMetric).where(
                    MediaMetric.project_id == project_id,
                    MediaMetric.platform == "youtube",
                    MediaMetric.date != "total",
                    MediaMetric.date >= cutoff,
                )
            ).all()
            hours = [float(m.values["watch_time_h"]) for m in rows if "watch_time_h" in m.values]
        return round(sum(hours), 1) if hours else None

    # --- contratos (CORE) -------------------------------------------------------------------
    def research(self, topic: str) -> Report:
        """Contrato ``MediaService``: lo que STANLEY sabe de verdad de un tema (con fuentes)."""
        projects = self.planner.projects()
        facts, opinions, hypotheses = [], 0, 0
        for p in projects:
            report = self.research_db.report(p["id"], topic)
            facts += [
                {
                    "text": f["text"],
                    "source": (f.get("source") or {}).get("title"),
                    "verification": f["verification"],
                    "project": p["name"],
                }
                for f in report["facts"]
            ]
            opinions += len(report["opinions"])
            hypotheses += len(report["hypotheses"])
        if facts:
            summary = (
                f"{len(facts)} hechos con fuente sobre «{topic}» ({opinions} opiniones y "
                f"{hypotheses} hipótesis aparte). La búsqueda web está pendiente"
            )
        else:
            summary = (
                f"No hay hechos con fuente registrados sobre «{topic}». STANLEY MEDIA no inventa "
                "datos: registra fuentes en Research (la búsqueda web está pendiente de un "
                "proveedor)"
            )
        return Report(
            "STANLEY MEDIA · investigación", summary, {"topic": topic, "facts": facts[:30]}
        )

    def studio_summary(self, request: str) -> Report:
        """Contrato ``MediaStudio`` (CORE): estado real del estudio, sin producir nada."""
        projects = self.planner.projects()
        box = toolbox()
        local = [name for name, c in box.describe()["capabilities"].items() if c["available"]]
        data = {
            "request": request,
            "projects": [{"id": p["id"], "name": p["name"]} for p in projects[:20]],
            "local_capabilities": local,
            "pending": [
                "generación de imágenes por IA",
                "voz en español",
                "transcripción",
                "vídeo por IA",
                "publicación en redes",
            ],
        }
        if not projects:
            text = (
                "STANLEY MEDIA no tiene proyectos todavía. Crea uno en /media (canal, objetivos, "
                "plataformas y frecuencia) y empieza por el calendario y los guiones"
            )
        else:
            text = (
                f"{len(projects)} proyectos multimedia. En este equipo se puede: "
                f"{', '.join(local) or 'nada (ffmpeg no instalado)'}. Pendiente de proveedores: "
                "imágenes y vídeo por IA, voz en español, transcripción y publicación"
            )
        return Report("STANLEY MEDIA", text, data)


def _script_dict(r: MediaScript) -> dict[str, Any]:
    return {
        "id": r.id,
        "content_id": r.content_id,
        "version": r.version,
        "format": r.format,
        "language": r.language,
        "tone": r.tone,
        "target_seconds": r.target_seconds,
        "sections": r.sections,
        "origin": r.origin,
        "meta": r.meta,
        "created_by": r.created_by,
        "created_at": r.created_at.isoformat(),
    }


def _post_dict(r: MediaPost) -> dict[str, Any]:
    return {
        "id": r.id,
        "content_id": r.content_id,
        "platform": r.platform,
        "text": r.text,
        "hashtags": r.hashtags,
        "asset_ids": r.asset_ids,
        "checks": r.checks,
        "status": r.status,
        "api_response": r.api_response,
        "created_by": r.created_by,
        "created_at": r.created_at.isoformat(),
    }


def _ledger_dict(r: MediaLedgerEntry) -> dict[str, Any]:
    return {
        "id": r.id,
        "date": r.date,
        "kind": r.kind,
        "category": r.category,
        "amount": r.amount,
        "currency": r.currency,
        "source": r.source,
        "note": r.note,
        "content_id": r.content_id,
        "created_by": r.created_by,
    }


def subtitle_dict(r: MediaSubtitle) -> dict[str, Any]:
    return {
        "id": r.id,
        "content_id": r.content_id,
        "language": r.language,
        "version": r.version,
        "cues": r.cues,
        "origin": r.origin,
        "created_by": r.created_by,
        "created_at": r.created_at.isoformat(),
    }


def content_folder(engine: MediaEngine, content_id: str) -> tuple[dict[str, Any], Path]:
    content = engine.planner.content(content_id)
    return content, engine.library.project_dir(content["project_id"])


__all__ = ["MediaContent", "MediaEngine", "MediaError", "content_folder", "subtitle_dict"]
