"""Studio: procesamiento multimedia real (ffmpeg vía COMPUTER ENGINE) para el MediaEngine.

Cada operación:
1. toma recursos de la biblioteca, sin modificarlos;
2. construye los argumentos de ffmpeg (``ops``, ``timeline``);
3. los ejecuta como tarea del COMPUTER ENGINE (política, sandbox, registro);
4. registra el resultado como recurso **derivado**, con su origen y la operación exacta;
5. guarda el trabajo (``media_jobs``): comando, tarea del ordenador, duración y error.
"""

from __future__ import annotations

import shutil
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from stanley.backend.db.models import MediaJob, MediaScript, MediaSubtitle, MediaTimeline
from stanley.media import ops, repurpose
from stanley.media import subtitles as subs
from stanley.media import timeline as tl
from stanley.media.brand import contrast, rating
from stanley.media.planner import ContentIn
from stanley.media.runner import MediaRunError, MediaRunner
from stanley.media.scripts import calibrated_wpm
from stanley.media.tools import FLITE_VOICES, toolbox

if TYPE_CHECKING:
    from stanley.media.engine import MediaEngine

TEXTS = "derivados/_textos"
FONTS = "derivados/_fuentes"
TMP = "derivados/_tmp"
# operación → (tipos de entrada admitidos, extensión de salida por defecto)
OPERATIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "cut": (("video",), ".mp4"),
    "reframe": (("video",), ".mp4"),
    "speed": (("video",), ".mp4"),
    "frame": (("video",), ".png"),
    "burn_subtitles": (("video",), ".mp4"),
    "extract_audio": (("video",), ".wav"),
    "convert_audio": (("audio",), ".mp3"),
    "normalize": (("audio", "video"), ".wav"),
    "denoise": (("audio", "video"), ".wav"),
    "trim_audio": (("audio",), ".wav"),
    "voice_shape": (("audio",), ".wav"),
    "waveform": (("audio",), ".png"),
}
MAX_REPURPOSE = 6


# Límites del sandbox para renders y procesos largos (más que los de una orden normal):
# ffmpeg reserva búferes por hilo y por entrada; su tamaño depende de la máquina.
HEAVY_LIMITS: dict[str, int] = {
    "timeout_s": 3600,
    "cpu_s": 7200,
    "file_mb": 8192,
    "memory_mb": 4096,
}


class Studio:
    def __init__(self, engine: MediaEngine) -> None:
        self.e = engine

    # --- utilidades -------------------------------------------------------------------------
    def _error(self, message: str, kind: str = "invalid") -> Exception:
        from stanley.media.engine import MediaError

        return MediaError(message, kind)

    def _textfile(self, folder: Path, text: str) -> str:
        rel = f"{TEXTS}/{uuid.uuid4().hex}.txt"
        (folder / TEXTS).mkdir(parents=True, exist_ok=True)
        (folder / rel).write_text(text, encoding="utf-8")
        return rel

    def _assets_info(self, project_id: str) -> dict[str, dict[str, Any]]:
        return self.e.project_assets(project_id)

    def _run(
        self,
        runner: MediaRunner,
        project_id: str,
        operation: str,
        args: list[str],
        *,
        inputs: list[str],
        params: dict[str, Any],
        actor: str,
        heavy: bool = False,
        loglevel: str = "error",
    ) -> Any:
        """Ejecuta ffmpeg y deja constancia del trabajo (también si falla)."""
        folder = self.e.library.project_dir(project_id)
        started = time.monotonic()
        limits: dict[str, Any] = dict(HEAVY_LIMITS) if heavy else {}
        job = MediaJob(
            project_id=project_id,
            operation=operation,
            params=params,
            inputs=inputs,
            command=["ffmpeg", "-y", *args],
            status="failed",
            created_by=actor,
        )
        try:
            result = runner.ffmpeg(
                args, folder, title=f"{operation} ({project_id[:8]})", loglevel=loglevel, **limits
            )
            job.status, job.computer_task_id = "done", result.task_id
            return result
        except MediaRunError as exc:
            job.error = str(exc)[:4000]
            job.computer_task_id = exc.result.task_id if exc.result else ""
            raise self._error(str(exc), "failed") from exc
        finally:
            job.duration_s = round(time.monotonic() - started, 3)
            with self.e.db.transaction() as s:
                s.add(job)
                s.flush()
                self._last_job = job.id

    def _register(
        self,
        runner: MediaRunner,
        project_id: str,
        rel: str,
        *,
        actor: str,
        operation: dict[str, Any],
        parent_id: str | None,
        origin: str = "derived",
        name: str = "",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        asset = self.e.library.register_output(
            project_id,
            rel,
            runner,
            actor=actor,
            operation=operation | {"job": self._last_job},
            parent_id=parent_id,
            origin=origin,
            name=name,
            tags=tags,
        )
        with self.e.db.transaction() as s:
            job = s.get(MediaJob, self._last_job)
            if job is not None:
                job.output_asset_id = asset["id"]
        return asset

    # --- operaciones sobre un recurso -------------------------------------------------------
    def process(
        self, asset_id: str, operation: str, params: dict[str, Any], *, actor: str
    ) -> dict[str, Any]:
        if operation not in OPERATIONS:
            raise self._error(f"Operación desconocida. Opciones: {sorted(OPERATIONS)}")
        kinds, default_ext = OPERATIONS[operation]
        asset = self.e.library.get(asset_id)
        if asset["kind"] not in kinds:
            raise self._error(f"«{operation}» no se aplica a un recurso de tipo {asset['kind']}")
        runner = self.e.runner(actor)
        project_id = asset["project_id"]
        ext = params.get("format") if operation == "convert_audio" else default_ext
        if ext not in (default_ext, *ops.AUDIO_CODECS):
            raise self._error("Formato de salida no admitido")
        out = self.e.library.new_output_path(
            project_id, f"{Path(asset['name']).stem}-{operation}", str(ext)
        )
        args = self._args(operation, asset, out, params, project_id)
        heavy = asset["kind"] == "video" and operation not in ("frame", "extract_audio")
        self._run(
            runner,
            project_id,
            operation,
            args,
            inputs=[asset_id],
            params=params,
            actor=actor,
            heavy=heavy,
        )
        result = self._register(
            runner,
            project_id,
            out,
            actor=actor,
            operation={"op": operation, "params": params, "source": asset_id},
            parent_id=asset_id,
        )
        self.e.log(
            "asset.derive", actor, {"asset": result["id"], "op": operation, "from": asset_id}
        )
        return result

    def _args(
        self, op: str, asset: dict[str, Any], out: str, p: dict[str, Any], project_id: str
    ) -> list[str]:
        src = asset["path"]
        has_audio = bool(asset["meta"].get("acodec"))
        try:
            return self._build(op, src, out, p, has_audio, project_id)
        except (KeyError, TypeError, ValueError) as exc:
            raise self._error(f"Parámetros no válidos para {op}: {exc}") from exc

    def _build(
        self, op: str, src: str, out: str, p: dict[str, Any], has_audio: bool, project_id: str
    ) -> list[str]:
        simple: dict[str, Any] = {
            "cut": lambda: ops.cut(src, out, float(p["start"]), float(p["end"]), has_audio),
            "reframe": lambda: ops.reframe(
                src, out, int(p["width"]), int(p["height"]), str(p.get("mode", "cover"))
            ),
            "speed": lambda: ops.speed(src, out, float(p["factor"]), has_audio),
            "frame": lambda: ops.frame(src, out, float(p.get("at", 0))),
            "extract_audio": lambda: ops.extract_audio(src, out),
            "convert_audio": lambda: ops.convert_audio(src, out),
            "normalize": lambda: ops.normalize(src, out, float(p.get("lufs", -16))),
            "denoise": lambda: ops.denoise(src, out, float(p.get("strength", 12))),
            "trim_audio": lambda: ops.trim_audio(src, out, float(p["start"]), float(p["end"])),
            "voice_shape": lambda: ops.voice_shape(
                src, out, rate=float(p.get("rate", 1)), pitch=float(p.get("pitch", 1))
            ),
            "waveform": lambda: ops.waveform(src, out),
        }
        if op == "burn_subtitles":
            srt = self._subtitle_file(str(p["subtitle_id"]), project_id)
            fonts = self._fonts(self.e.library.project_dir(project_id), self.e.brand_of(project_id))
            return ops.burn_subtitles(
                src,
                srt,
                out,
                font=fonts["font"],
                size=int(p.get("size", 18)),
                fontsdir=fonts["fontsdir"],
            )
        return simple[op]()  # type: ignore[no-any-return]

    def _font(self, brand: dict[str, Any] | None) -> str | None:
        preferred = [f for f, ok in (brand or {}).get("fonts_installed", {}).items() if ok]
        return toolbox().font(preferred)

    def _fonts(self, folder: Path, brand: dict[str, Any] | None) -> dict[str, str | None]:
        """Fuente para dibujar texto: se copia una vez a la carpeta del proyecto y se usa con
        ruta relativa (Windows no trae fontconfig y la política no admite rutas absolutas)."""
        family = self._font(brand)
        source = toolbox().font_file([family] if family else None)
        if source is None:
            return {"font": family, "fontfile": None, "fontsdir": None}
        target = folder / FONTS / source.name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        return {"font": family, "fontfile": f"{FONTS}/{source.name}", "fontsdir": FONTS}

    def silences(
        self, asset_id: str, *, actor: str, noise_db: float = -35, min_s: float = 0.35
    ) -> list[dict[str, float]]:
        asset = self.e.library.get(asset_id)
        if asset["kind"] not in ("audio", "video"):
            raise self._error("Solo audio o vídeo")
        runner = self.e.runner(actor)
        result = self._run(
            runner,
            asset["project_id"],
            "silence_detect",
            ops.silence_detect(asset["path"], noise_db, min_s),
            inputs=[asset_id],
            params={"noise_db": noise_db, "min_s": min_s},
            actor=actor,
            loglevel="info",
        )
        return subs.parse_silences(result.output)

    # --- narración --------------------------------------------------------------------------
    def narrate(
        self,
        script_id: str,
        *,
        actor: str,
        voice: str = "slt",
        pause_s: float = 0.6,
        rate: float = 1.0,
        pitch: float = 1.0,
        allow_language_mismatch: bool = False,
    ) -> dict[str, Any]:
        """Narración local con flite desde un guion: un audio nuevo en la biblioteca."""
        if not toolbox().has("local_tts"):
            raise self._error(
                "Este ffmpeg no incluye flite: la voz local no está disponible. "
                "Las voces de otros proveedores están pendientes",
                "unavailable",
            )
        if voice not in FLITE_VOICES:
            raise self._error(f"Voz no disponible. Voces locales: {FLITE_VOICES}")
        if not 0 <= pause_s <= 3:
            raise self._error("La pausa entre párrafos debe estar entre 0 y 3 s")
        script = self.e.script(script_id)
        if script["language"] != "en" and not allow_language_mismatch:
            raise self._error(
                "Las voces locales (flite) solo hablan inglés: este guion está en "
                f"«{script['language']}» y sonaría mal. Una voz en ese idioma necesita un "
                "proveedor de voz (pendiente). Si aun así quieres una prueba, confírmalo",
                "conflict",
            )
        paragraphs = [s["text"] for s in script["sections"] if s["text"].strip()]
        if not paragraphs:
            raise self._error("El guion no tiene texto que narrar")
        content, folder = self._content_folder(script["content_id"])
        project_id = content["project_id"]
        runner = self.e.runner(actor)
        temp: list[str] = []
        try:
            segments = []
            for i, text in enumerate(paragraphs):
                tf = self._textfile(folder, text)
                temp.append(tf)
                seg = f"{TMP}/{uuid.uuid4().hex}.wav"
                (folder / TMP).mkdir(parents=True, exist_ok=True)
                temp.append(seg)
                pause = pause_s if i < len(paragraphs) - 1 else 0.0
                self._run(
                    runner,
                    project_id,
                    "tts_segment",
                    ops.tts_flite(tf, seg, voice, pause),
                    inputs=[],
                    params={"voice": voice, "segment": i},
                    actor=actor,
                )
                segments.append(seg)
            joined = self.e.library.new_output_path(project_id, f"narracion-{voice}", ".wav")
            args = (
                ops.concat_audio(segments, joined)
                if len(segments) > 1
                else ["-i", segments[0], *ops.audio_out(joined)]
            )
            if rate != 1.0 or pitch != 1.0:
                staged = f"{TMP}/{uuid.uuid4().hex}.wav"
                temp.append(staged)
                args = (
                    [*args[:-1], staged]
                    if len(segments) > 1
                    else ["-i", segments[0], *ops.audio_out(staged)]
                )
                self._run(runner, project_id, "tts_join", args, inputs=[], params={}, actor=actor)
                args = ops.voice_shape(staged, joined, rate=rate, pitch=pitch)
            params = {
                "voice": voice,
                "pause_s": pause_s,
                "rate": rate,
                "pitch": pitch,
                "script": script_id,
                "version": script["version"],
            }
            self._run(runner, project_id, "narration", args, inputs=[], params=params, actor=actor)
            asset = self._register(
                runner,
                project_id,
                joined,
                actor=actor,
                origin="local_tts",
                operation={
                    "op": "narration",
                    "tool": "flite (ffmpeg)",
                    "params": params,
                    "language_mismatch": script["language"] != "en",
                },
                parent_id=None,
                name=f"Narración v{script['version']} ({voice})",
                tags=["narracion", "voz-sintetica"],
            )
        finally:
            for rel in temp:
                (folder / rel).unlink(missing_ok=True)
        self.e.library.update(
            asset["id"],
            rights={
                "license": "propia",
                "rights_holder": "voz sintética flite (CMU)",
                "attribution": "Voz generada localmente con flite",
            },
        )
        self.e.library.link(asset["id"], content["id"], "narration")
        measured = float(asset["meta"].get("duration_s") or 0)
        wpm = calibrated_wpm("\n\n".join(paragraphs), measured)
        self._store_wpm(script_id, wpm, measured)
        self.e.log(
            "narration.create", actor, {"asset": asset["id"], "script": script_id, "voice": voice}
        )
        return self.e.library.get(asset["id"]) | {
            "measured_seconds": measured,
            "calibrated_wpm": wpm,
            "estimated_seconds": script["meta"].get("estimated_seconds"),
        }

    def _store_wpm(self, script_id: str, wpm: int | None, measured: float) -> None:
        with self.e.db.transaction() as s:
            row = s.get(MediaScript, script_id)
            if row is not None:
                row.meta = row.meta | {"measured_narration_s": measured, "calibrated_wpm": wpm}

    def _content_folder(self, content_id: str) -> tuple[dict[str, Any], Path]:
        content = self.e.planner.content(content_id)
        return content, self.e.library.project_dir(content["project_id"])

    # --- subtítulos -------------------------------------------------------------------------
    def save_subtitles(
        self, content_id: str, language: str, cues: list[dict[str, Any]], *, origin: str, actor: str
    ) -> dict[str, Any]:
        clean = [
            {
                "start": round(float(c["start"]), 3),
                "end": round(float(c["end"]), 3),
                "text": str(c["text"]).strip()[:500],
            }
            for c in cues
        ]
        problems = subs.validate(clean)
        if problems:
            raise self._error("Subtítulos no válidos: " + "; ".join(problems[:5]))
        self.e.planner.content(content_id)
        from stanley.media.engine import subtitle_dict

        with self.e.db.transaction() as s:
            last = s.scalars(
                select(MediaSubtitle.version)
                .where(MediaSubtitle.content_id == content_id, MediaSubtitle.language == language)
                .order_by(MediaSubtitle.version.desc())
            ).first()
            row = MediaSubtitle(
                content_id=content_id,
                language=language,
                version=(last or 0) + 1,
                cues=clean,
                origin=origin,
                created_by=actor,
            )
            s.add(row)
            s.flush()
            saved = subtitle_dict(row)
        self.e.log("subtitles.save", actor, {"subtitle": saved["id"], "origin": origin})
        return saved | {"readability": _readability(clean)}

    def subtitles_from_narration(
        self, content_id: str, narration_asset_id: str, script_id: str, *, actor: str
    ) -> dict[str, Any]:
        """Sincroniza el texto del guion con la narración real (duración y silencios)."""
        audio = self.e.library.get(narration_asset_id)
        script = self.e.script(script_id)
        duration = float(audio["meta"].get("duration_s") or 0)
        if audio["kind"] != "audio" or duration <= 0:
            raise self._error("Hace falta un audio de narración con duración conocida")
        silences = self.silences(narration_asset_id, actor=actor, noise_db=-40, min_s=0.3)
        paragraphs = [s["text"] for s in script["sections"] if s["text"].strip()]
        cues = subs.from_narration(paragraphs, duration, silences)
        saved = self.save_subtitles(
            content_id,
            script["language"],
            cues,
            origin="sincronizado con la narración (estimado)",
            actor=actor,
        )
        return saved | {
            "silences_found": len(silences),
            "paragraphs": len(paragraphs),
            "note": "Tiempos estimados por longitud de texto y ajustados a los "
            "silencios reales; revísalos",
        }

    def subtitle(self, subtitle_id: str) -> dict[str, Any]:
        from stanley.media.engine import subtitle_dict

        with self.e.db.transaction() as s:
            row = s.get(MediaSubtitle, subtitle_id)
            if row is None:
                raise self._error("Pista de subtítulos inexistente", "not_found")
            return subtitle_dict(row) | {"readability": _readability(row.cues)}

    def subtitle_tracks(self, content_id: str) -> list[dict[str, Any]]:
        from stanley.media.engine import subtitle_dict

        with self.e.db.transaction() as s:
            rows = s.scalars(
                select(MediaSubtitle)
                .where(MediaSubtitle.content_id == content_id)
                .order_by(MediaSubtitle.language, MediaSubtitle.version)
            )
            return [subtitle_dict(r) for r in rows]

    def _subtitle_file(self, subtitle_id: str, project_id: str) -> str:
        track = self.subtitle(subtitle_id)
        content = self.e.planner.content(track["content_id"])
        if content["project_id"] != project_id:
            raise self._error("Esos subtítulos son de otro proyecto")
        folder = self.e.library.project_dir(project_id)
        rel = f"{TEXTS}/{subtitle_id}-v{track['version']}.srt"
        (folder / TEXTS).mkdir(parents=True, exist_ok=True)
        (folder / rel).write_text(subs.to_srt(track["cues"]), encoding="utf-8")
        return rel

    def export_subtitles(self, subtitle_id: str, fmt: str, *, actor: str) -> dict[str, Any]:
        if fmt not in ("srt", "vtt"):
            raise self._error("Formato: srt o vtt")
        track = self.subtitle(subtitle_id)
        content = self.e.planner.content(track["content_id"])
        text = subs.to_srt(track["cues"]) if fmt == "srt" else subs.to_vtt(track["cues"])
        name = f"subtitulos-{track['language']}-v{track['version']}.{fmt}"
        asset = self.e.library.add_upload(
            content["project_id"],
            name,
            text.encode("utf-8"),
            self.e.runner(actor),
            actor=actor,
            tags=["subtitulos", track["language"]],
        )
        self.e.library.link(asset["id"], content["id"], f"subtitles-{track['language']}")
        return asset

    # --- línea de tiempo --------------------------------------------------------------------
    def save_timeline(
        self, content_id: str, data: tl.Timeline, *, actor: str, note: str = ""
    ) -> dict[str, Any]:
        content = self.e.planner.content(content_id)
        assets = self._assets_info(content["project_id"])
        info = tl.plan(data, assets)  # comprueba recursos y duraciones antes de guardar
        with self.e.db.transaction() as s:
            last = s.scalars(
                select(MediaTimeline.version)
                .where(MediaTimeline.content_id == content_id)
                .order_by(MediaTimeline.version.desc())
            ).first()
            row = MediaTimeline(
                content_id=content_id,
                version=(last or 0) + 1,
                data=data.model_dump(),
                note=note[:2000],
                created_by=actor,
            )
            s.add(row)
            s.flush()
            saved = _timeline_dict(row)
        self.e.log("timeline.save", actor, {"timeline": saved["id"], "version": saved["version"]})
        return saved | {"plan": info}

    def timelines(self, content_id: str) -> list[dict[str, Any]]:
        with self.e.db.transaction() as s:
            rows = s.scalars(
                select(MediaTimeline)
                .where(MediaTimeline.content_id == content_id)
                .order_by(MediaTimeline.version)
            )
            return [_timeline_dict(r) for r in rows]

    def timeline(self, timeline_id: str) -> dict[str, Any]:
        with self.e.db.transaction() as s:
            row = s.get(MediaTimeline, timeline_id)
            if row is None:
                raise self._error("Línea de tiempo inexistente", "not_found")
            return _timeline_dict(row)

    def render(self, timeline_id: str, *, actor: str, preview: bool = False) -> dict[str, Any]:
        saved = self.timeline(timeline_id)
        content, folder = self._content_folder(saved["content_id"])
        project_id = content["project_id"]
        data = tl.Timeline.model_validate(saved["data"])
        assets = self._assets_info(project_id)
        textfiles = [self._textfile(folder, t.text) for t in data.texts]
        srt = (
            self._subtitle_file(data.subtitles.subtitle_id, project_id) if data.subtitles else None
        )
        kind = "vista-previa" if preview else "render"
        out = self.e.library.new_output_path(project_id, f"{kind}-v{saved['version']}", ".mp4")
        runner = self.e.runner(actor)
        args, info = tl.build(
            data,
            assets,
            out,
            textfiles=textfiles,
            subtitle_file=srt,
            preview=preview,
            **self._fonts(folder, self.e.brand_of(project_id)),
        )
        self._run(
            runner,
            project_id,
            kind,
            args,
            inputs=sorted(tl.asset_ids(data)),
            params={"timeline": timeline_id, "version": saved["version"]},
            actor=actor,
            heavy=True,
        )
        first = data.video[0].asset_id if data.video else None
        asset = self._register(
            runner,
            project_id,
            out,
            actor=actor,
            operation={
                "op": kind,
                "timeline": timeline_id,
                "version": saved["version"],
                "inputs": sorted(tl.asset_ids(data)),
                "plan": info,
            },
            parent_id=first,
            name=f"{content['title']} · {kind} v{saved['version']}",
            tags=[kind],
        )
        self.e.library.link(asset["id"], content["id"], "preview" if preview else "video")
        self.e.log(
            "timeline.render",
            actor,
            {"asset": asset["id"], "timeline": timeline_id, "preview": preview},
        )
        if not preview:
            self.e.remember(
                project_id,
                "historial",
                f"Render v{saved['version']}: {content['title']}",
                f"Duración {info['total_s']} s; avisos: {info['warnings']}",
                asset=asset["id"],
                timeline=timeline_id,
            )
        return asset | {"plan": info}

    # --- miniaturas -------------------------------------------------------------------------
    def thumbnails(
        self,
        content_id: str,
        *,
        actor: str,
        text: str,
        variants: list[dict[str, Any]],
        image_asset_id: str | None = None,
        width: int = 1280,
        height: int = 720,
    ) -> list[dict[str, Any]]:
        """Composición de miniaturas (no generación por IA) y su comprobación de legibilidad."""
        content, folder = self._content_folder(content_id)
        project_id = content["project_id"]
        brand = self.e.brand_of(project_id)
        palette = (brand or {}).get("palette") or ["#101828", "#FFFFFF", "#FFD400"]
        image = None
        if image_asset_id:
            img = self.e.library.get(image_asset_id)
            if img["kind"] != "image" or img["project_id"] != project_id:
                raise self._error("La imagen de fondo debe ser una imagen de este proyecto")
            image = img["path"]
        if not 1 <= len(variants) <= 6:
            raise self._error("Entre 1 y 6 variantes")
        runner = self.e.runner(actor)
        out_assets = []
        for i, v in enumerate(variants, 1):
            options = {
                "background": palette[0],
                "text_color": palette[1] if len(palette) > 1 else "#FFFFFF",
                "text_size": 96,
                "position": "center",
                "box": None,
                "darken": 0.35 if image else 0.0,
                "text": text,
            } | v
            tf = self._textfile(folder, str(options["text"]))
            fonts = self._fonts(folder, brand)
            out = self.e.library.new_output_path(project_id, f"miniatura-{i}", ".png")
            args = ops.thumbnail(
                out,
                width=width,
                height=height,
                background=options["background"],
                textfile=tf,
                font=fonts["font"],
                fontfile=fonts["fontfile"],
                text_color=options["text_color"],
                text_size=int(options["text_size"]),
                position=options["position"],
                box=options["box"],
                image=image,
                darken=float(options["darken"]),
            )
            self._run(
                runner,
                project_id,
                "thumbnail",
                args,
                inputs=[image_asset_id] if image_asset_id else [],
                params=options,
                actor=actor,
            )
            asset = self._register(
                runner,
                project_id,
                out,
                actor=actor,
                operation={
                    "op": "thumbnail",
                    "variant": i,
                    **options,
                    "method": "composición (no generada por IA)",
                },
                parent_id=image_asset_id,
                name=f"Miniatura {i}: {content['title']}",
                tags=["miniatura"],
            )
            self.e.library.link(asset["id"], content["id"], "thumbnail")
            out_assets.append(asset | {"legibility": _legibility(options, bool(image))})
        return out_assets

    # --- reutilización ----------------------------------------------------------------------
    def repurpose(
        self,
        content_id: str,
        *,
        actor: str,
        video_asset_id: str,
        targets: list[str],
        segments: list[dict[str, Any]] | None = None,
        hashtags: list[str] | None = None,
        cta: str = "",
        mode: str = "blur",
    ) -> dict[str, Any]:
        source = self.e.planner.content(content_id)
        video = self.e.library.get(video_asset_id)
        if video["kind"] != "video" or video["project_id"] != source["project_id"]:
            raise self._error("Hace falta un vídeo de este proyecto")
        targets = [t for t in targets if t in repurpose.CLIP_TARGETS]
        if not targets:
            raise self._error(f"Plataformas de clips: {repurpose.CLIP_TARGETS}")
        script = self.e.latest_script(content_id)
        chosen = segments or (
            repurpose.segments_from_script(script["sections"], 60) if script else []
        )
        if not chosen:
            raise self._error("Indica los fragmentos (inicio y fin) o crea antes el guion")
        if len(chosen) * len(targets) > MAX_REPURPOSE:
            raise self._error(f"Como máximo {MAX_REPURPOSE} piezas por vez")
        tracks = [
            t for t in self.subtitle_tracks(content_id) if t["language"] == source["language"]
        ]
        cues = tracks[-1]["cues"] if tracks else []
        created = []
        for seg in chosen:
            for target in targets:
                created.append(
                    self._one_clip(
                        source, video, seg, target, cues, hashtags or [], cta, mode, actor
                    )
                )
        self.e.remember(
            source["project_id"],
            "decision",
            f"Reutilización de «{source['title']}»",
            f"{len(created)} piezas para {targets}",
            content=content_id,
        )
        return {
            "created": created,
            "subtitles_used": bool(cues),
            "note": "Hook, subtítulos y CTA adaptados por reglas; la reescritura creativa con "
            "IA está pendiente de un modelo de texto",
        }

    def _one_clip(
        self,
        source: dict[str, Any],
        video: dict[str, Any],
        seg: dict[str, Any],
        target: str,
        cues: list[dict[str, Any]],
        hashtags: list[str],
        cta: str,
        mode: str,
        actor: str,
    ) -> dict[str, Any]:
        title = str(seg.get("title") or source["title"])[:300]
        child = self.e.planner.add_content(
            source["project_id"],
            ContentIn(
                title=title,
                platform=target,
                format=repurpose.TARGET_FORMATS[target],
                language=source["language"],
                parent_id=source["id"],
                objective=f"Derivado de «{source['title']}»",
                keywords=source["keywords"],
            ),
            actor=actor,
        )
        part = repurpose.shift_cues(cues, float(seg["start"]), float(seg["end"]))
        sub_id = None
        if part:
            sub_id = self.save_subtitles(
                child["id"], source["language"], part, origin="del contenido original", actor=actor
            )["id"]
        timeline = repurpose.clip_timeline(
            seg, video["id"], target, hook=title, cta=cta, subtitle_id=sub_id, mode=mode
        )
        saved = self.save_timeline(child["id"], timeline, actor=actor, note="reutilización")
        clip = self.render(saved["id"], actor=actor)
        text = repurpose.caption(title, str(seg.get("text", ""))[:600], hashtags, cta, target)
        self.e.planner.update_content(
            child["id"],
            ContentIn(
                title=text["title"],
                description=text["text"],
                platform=target,
                format=repurpose.TARGET_FORMATS[target],
                language=source["language"],
                parent_id=source["id"],
                objective=child["objective"],
                keywords=source["keywords"],
            ),
        )
        return {
            "content_id": child["id"],
            "platform": target,
            "asset_id": clip["id"],
            "duration_s": clip["meta"].get("duration_s"),
            "caption": text,
        }

    def carousel(self, content_id: str, *, actor: str) -> list[dict[str, Any]]:
        script = self.e.latest_script(content_id)
        if not script:
            raise self._error("Hace falta un guion para el carrusel")
        content = self.e.planner.content(content_id)
        slides = repurpose.carousel_slides(
            script["sections"], content["title"], script["meta"].get("cta", "")
        )
        assets = []
        for slide in slides:
            text = slide["title"] + (f"\n\n{slide['body']}" if slide["body"] else "")
            assets += self.thumbnails(
                content_id,
                actor=actor,
                text=_wrap_text(text, 26),
                variants=[{"text_size": 58 if slide["body"] else 80}],
                width=1080,
                height=1350,
            )
        return assets


def _wrap_text(text: str, width: int) -> str:
    return "\n".join("\n".join(subs.wrap(p, width)) for p in text.split("\n"))


def _legibility(options: dict[str, Any], over_image: bool) -> dict[str, Any]:
    background = options["box"] or options["background"]
    ratio = contrast(options["text_color"], background)
    words = len(str(options["text"]).split())
    return {
        "contrast": round(ratio, 2),
        "rating": rating(ratio),
        "words": words,
        "note": "Sobre una imagen el contraste depende de la zona: se mide contra el color de "
        "fondo o de la caja"
        if over_image
        else "",
    }


def _readability(cues: list[dict[str, Any]]) -> dict[str, Any]:
    from stanley.media.multilang import subtitle_readability

    return subtitle_readability(cues)


def _timeline_dict(r: MediaTimeline) -> dict[str, Any]:
    return {
        "id": r.id,
        "content_id": r.content_id,
        "version": r.version,
        "data": r.data,
        "note": r.note,
        "created_by": r.created_by,
        "created_at": r.created_at.isoformat(),
    }
