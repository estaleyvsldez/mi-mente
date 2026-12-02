"""Video Editor Engine: línea de tiempo no destructiva y su render con ffmpeg.

La línea de tiempo es un documento JSON versionado (cada guardado es una versión nueva). Hace
referencia a recursos de la biblioteca **sin modificarlos**. Tiene:
- **vídeo** (pista principal, secuencial): clips de vídeo o imágenes, con entrada y salida,
  velocidad, encaje (cover, contain o blur), audio propio opcional y transición con el clip
  anterior (``xfade``);
- **superposiciones**: imágenes en una posición, entre dos instantes;
- **textos**: van por ``textfile``, así que no se interpretan como filtros;
- **audio**: narración, música o efectos, con su inicio, volumen y fundidos. La música exige
  una **licencia declarada**;
- **subtítulos**: una pista de subtítulos del contenido, integrada en el vídeo si se pide.

El render produce un archivo **nuevo** con un único ``filter_complex``. La vista previa es el
mismo render, a baja resolución.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from stanley.media import ops

# Hilos por decodificador y en el grafo. Sin límite, ffmpeg reserva búferes por hilo y por
# entrada: un render con 6 entradas superaba 1 GB de memoria reservada (RLIMIT_DATA del sandbox)
# con solo ~400 MB en uso, y crecería con el número de núcleos del equipo.
DECODER_THREADS = 2
ENCODER_THREADS = 4
TRANSITIONS = ("fade", "dissolve", "wipeleft", "wiperight", "slideleft", "slideup", "circleopen")
FPS = (24, 25, 30, 50, 60)
POSITIONS = {
    "top-left": ("40", "40"),
    "top-right": ("W-w-40", "40"),
    "bottom-left": ("40", "H-h-40"),
    "bottom-right": ("W-w-40", "H-h-40"),
    "center": ("(W-w)/2", "(H-h)/2"),
}


class TimelineError(ValueError):
    pass


class Transition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = "fade"
    duration: float = Field(default=0.5, gt=0, le=5)

    @model_validator(mode="after")
    def _known(self) -> Transition:
        if self.type not in TRANSITIONS:
            raise ValueError(f"Transición desconocida. Opciones: {TRANSITIONS}")
        return self


class VideoClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: str = Field(max_length=36)
    in_s: float = Field(default=0.0, ge=0)
    out_s: float | None = Field(default=None, gt=0)  # None = hasta el final (vídeo)
    duration_s: float | None = Field(default=None, gt=0, le=600)  # imágenes
    speed: float = Field(default=1.0, ge=0.25, le=4)
    fit: Literal["cover", "contain", "blur"] = "cover"
    keep_audio: bool = True
    volume: float = Field(default=1.0, ge=0, le=4)
    transition: Transition | None = None  # con el clip anterior


class Overlay(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: str = Field(max_length=36)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    position: str = "top-right"
    width: int = Field(default=240, ge=16, le=3840)


class TextClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=500)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    position: Literal["top", "center", "bottom", "left"] = "bottom"
    size: int = Field(default=56, ge=8, le=400)
    color: str = "#FFFFFF"
    box: str | None = "#000000"
    font: str | None = None


class AudioClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: str = Field(max_length=36)
    role: Literal["narration", "music", "sfx"] = "narration"
    in_s: float = Field(default=0.0, ge=0)
    out_s: float | None = Field(default=None, gt=0)
    start: float = Field(default=0.0, ge=0)
    volume: float = Field(default=1.0, ge=0, le=4)
    fade_in: float = Field(default=0.0, ge=0, le=10)
    fade_out: float = Field(default=0.0, ge=0, le=10)


class SubtitleTrack(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subtitle_id: str = Field(max_length=36)
    burn: bool = True
    size: int = Field(default=18, ge=8, le=80)


class Timeline(BaseModel):
    model_config = ConfigDict(extra="forbid")
    width: int = Field(default=1920, ge=64, le=3840)
    height: int = Field(default=1080, ge=64, le=3840)
    fps: int = 30
    background: str = "#000000"
    video: list[VideoClip] = Field(default_factory=list, max_length=200)
    overlays: list[Overlay] = Field(default_factory=list, max_length=50)
    texts: list[TextClip] = Field(default_factory=list, max_length=100)
    audio: list[AudioClip] = Field(default_factory=list, max_length=50)
    subtitles: SubtitleTrack | None = None

    @model_validator(mode="after")
    def _check(self) -> Timeline:
        if self.fps not in FPS:
            raise ValueError(f"FPS admitidos: {FPS}")
        if self.width % 2 or self.height % 2:
            raise ValueError("Ancho y alto deben ser pares (H.264)")
        spans: list[Overlay | TextClip] = [*self.overlays, *self.texts]
        for item in spans:
            if item.end <= item.start:
                raise ValueError("Cada superposición o texto debe terminar después de empezar")
        return self


def asset_ids(t: Timeline) -> set[str]:
    return (
        {c.asset_id for c in t.video}
        | {o.asset_id for o in t.overlays}
        | {a.asset_id for a in t.audio}
    )


def _clip_span(clip: VideoClip, info: dict[str, Any]) -> tuple[float, float]:
    """(entrada, salida) en el recurso, comprobadas contra su duración real."""
    if info["kind"] == "image":
        if not clip.duration_s:
            raise TimelineError(f"La imagen {info['name']} necesita una duración")
        return 0.0, clip.duration_s
    if info["kind"] != "video":
        raise TimelineError(f"{info['name']} no es un vídeo ni una imagen")
    total = float(info["meta"].get("duration_s") or 0)
    out = clip.out_s if clip.out_s is not None else total
    if out > total + 0.05:
        raise TimelineError(f"{info['name']}: la salida {out:g} s supera su duración {total:g} s")
    if out <= clip.in_s:
        raise TimelineError(f"{info['name']}: la salida debe ser posterior a la entrada")
    return clip.in_s, out


def plan(t: Timeline, assets: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Duraciones, posiciones y comprobaciones (sin ejecutar nada)."""
    missing = sorted(asset_ids(t) - set(assets))
    if missing:
        raise TimelineError(f"Recursos inexistentes en este proyecto: {missing}")
    problems: list[str] = []
    warnings: list[str] = []
    starts, durations, position = _video_plan(t, assets, problems)
    problems += _audio_problems(t, assets) + _overlay_problems(t, assets)
    voice = [c for c in t.audio if c.role != "music"]  # la música larga se corta: es lo normal
    voice_end = max((c.start + _audio_len(c, assets[c.asset_id]) for c in voice), default=0.0)
    audio_end = max((c.start + _audio_len(c, assets[c.asset_id]) for c in t.audio), default=0.0)
    total = position if t.video else audio_end
    if not t.video and not t.audio:
        problems.append("La línea de tiempo está vacía")
    if t.video and voice_end > total + 0.05:
        warnings.append(
            f"La narración termina en {voice_end:.1f} s y el vídeo en {total:.1f} s: se corta"
        )
    unlicensed = sorted(
        {assets[i]["name"] for i in asset_ids(t) if assets[i]["license"] in ("", "desconocida")}
    )
    if unlicensed:
        warnings.append(
            f"Recursos sin licencia declarada (revísalo antes de publicar): {unlicensed}"
        )
    return {
        "total_s": round(total, 3),
        "clip_starts": starts,
        "clip_durations": [round(d, 3) for d in durations],
        "problems": problems,
        "warnings": warnings,
    }


def _video_plan(
    t: Timeline, assets: dict[str, dict[str, Any]], problems: list[str]
) -> tuple[list[float], list[float], float]:
    starts: list[float] = []
    durations: list[float] = []
    position = 0.0
    for i, clip in enumerate(t.video):
        a, b = _clip_span(clip, assets[clip.asset_id])
        d = (b - a) / clip.speed
        if clip.transition and i == 0:
            problems.append("El primer clip no puede tener transición de entrada")
        elif clip.transition:
            if clip.transition.duration >= min(d, durations[-1]):
                problems.append(f"Clip {i + 1}: la transición es más larga que los clips")
            position -= clip.transition.duration
        starts.append(round(position, 3))
        durations.append(d)
        position += d
    return starts, durations, position


def _audio_problems(t: Timeline, assets: dict[str, dict[str, Any]]) -> list[str]:
    problems = []
    for clip in t.audio:
        info = assets[clip.asset_id]
        if info["kind"] not in ("audio", "video"):
            problems.append(f"{info['name']} no tiene audio")
        if clip.role == "music" and info["license"] in ("", "desconocida"):
            problems.append(
                f"La música «{info['name']}» no tiene licencia declarada: declara una licencia "
                "(propia, CC, comercial o uso autorizado) antes de usarla"
            )
    return problems


def _overlay_problems(t: Timeline, assets: dict[str, dict[str, Any]]) -> list[str]:
    problems = []
    for o in t.overlays:
        if assets[o.asset_id]["kind"] != "image":
            problems.append(f"{assets[o.asset_id]['name']}: solo se superponen imágenes")
        if o.position not in POSITIONS:
            problems.append(f"Posición de superposición desconocida: {o.position}")
    return problems


def _audio_len(clip: AudioClip, info: dict[str, Any]) -> float:
    total = float(info["meta"].get("duration_s") or 0)
    out = clip.out_s if clip.out_s is not None else total
    return max(0.0, min(out, total) - clip.in_s)


def build(
    t: Timeline,
    assets: dict[str, dict[str, Any]],
    out: str,
    *,
    textfiles: list[str],
    subtitle_file: str | None = None,
    font: str | None = None,
    fontfile: str | None = None,
    fontsdir: str | None = None,
    preview: bool = False,
) -> tuple[list[str], dict[str, Any]]:
    """Argumentos de ffmpeg para renderizar ``t`` en ``out``. ``textfiles[i]`` ↔ ``t.texts[i]``.

    ``fontfile``/``fontsdir``: fuente copiada en la carpeta del proyecto (ruta relativa). Así el
    texto se dibuja igual en Linux, Windows y macOS, tenga o no fontconfig el sistema.
    """
    info = plan(t, assets)
    if info["problems"]:
        raise TimelineError("; ".join(info["problems"]))
    total = info["total_s"]
    args: list[str] = []
    graph: list[str] = []
    n = 0  # índice de entrada

    def add_input(rel: str, loop_for: float | None = None) -> int:
        nonlocal n
        args.extend(["-threads", str(DECODER_THREADS)])  # memoria acotada (ver DECODER_THREADS)
        if loop_for is not None:
            args.extend(["-loop", "1", "-t", f"{loop_for:.3f}"])
        args.extend(["-i", rel])
        n += 1
        return n - 1

    main_v, main_a = _main_track(t, assets, info, graph, add_input)
    if main_v is None or main_a is None:
        graph.append(
            f"color=c={ops.color(t.background)}:s={t.width}x{t.height}:r={t.fps}:"
            f"d={total:.3f},format=yuv420p[vbg]"
        )
        graph.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={total:.3f}[abg]")
        main_v, main_a = "vbg", "abg"
    vlabel, alabel = main_v, main_a
    vlabel = _overlays(t, assets, graph, add_input, vlabel)
    for i, (clip, tf) in enumerate(zip(t.texts, textfiles, strict=True)):
        dt = ops.drawtext(
            tf,
            font=clip.font or font,
            size=clip.size,
            fontcolor=clip.color,
            position=clip.position,
            box=clip.box,
            start=clip.start,
            end=clip.end,
            border=0 if clip.box else 3,
            fontfile=None if clip.font else fontfile,
        )
        graph.append(f"[{vlabel}]{dt}[vt{i}]")
        vlabel = f"vt{i}"
    alabel = _audio_track(t, assets, graph, add_input, alabel)
    if subtitle_file and t.subtitles and t.subtitles.burn:
        vf = ops.burn_subtitles(
            "x", subtitle_file, "x", font=font, size=t.subtitles.size, fontsdir=fontsdir
        )[3]
        graph.append(f"[{vlabel}]{vf}[vs]")
        vlabel = "vs"
    if preview:
        graph.append(f"[{vlabel}]scale=-2:360[vp]")
        vlabel = "vp"
        codec = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p"]
    else:
        codec = ops.VIDEO
    args += [
        "-filter_complex_threads",
        str(DECODER_THREADS),
        "-filter_complex",
        ";".join(graph),
        "-map",
        f"[{vlabel}]",
        "-map",
        f"[{alabel}]",
        *codec,
        "-threads",
        str(ENCODER_THREADS),
        *ops.AUDIO,
        "-t",
        f"{total:.3f}",
        *ops.FASTSTART,
        out,
    ]
    return args, info


def _main_track(
    t: Timeline,
    assets: dict[str, dict[str, Any]],
    info: dict[str, Any],
    graph: list[str],
    add_input: Any,
) -> tuple[str | None, str | None]:
    if not t.video:
        return None, None
    fit = ops.fit_filter
    labels = []
    for i, clip in enumerate(t.video):
        a_info = assets[clip.asset_id]
        d = info["clip_durations"][i]
        if a_info["kind"] == "image":
            k = add_input(a_info["path"], loop_for=d)
            src = f"[{k}:v]setpts=PTS-STARTPTS"
        else:
            k = add_input(a_info["path"])
            a, b = _clip_span(clip, a_info)
            src = f"[{k}:v]trim=start={a:.3f}:end={b:.3f},setpts=(PTS-STARTPTS)/{clip.speed:g}"
        if clip.fit == "blur":
            graph.append(f"{src}[pre{i}]")
            graph.append(ops.blur_fit(f"pre{i}", f"fit{i}", t.width, t.height))
            graph.append(f"[fit{i}]fps={t.fps},format=yuv420p,settb=AVTB[v{i}]")
        else:
            graph.append(
                f"{src},{fit(t.width, t.height, clip.fit, t.background)},fps={t.fps},"
                f"format=yuv420p,settb=AVTB[v{i}]"
            )
        has_audio = a_info["kind"] == "video" and bool(a_info["meta"].get("acodec"))
        if has_audio and clip.keep_audio:
            a, b = _clip_span(clip, a_info)
            graph.append(
                f"[{k}:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,"
                f"{ops.atempo_chain(clip.speed)},volume={clip.volume:g},"
                f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}]"
            )
        else:
            graph.append(
                f"anullsrc=r=48000:cl=stereo,atrim=duration={d:.3f},"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}]"
            )
        labels.append((f"v{i}", f"a{i}", d))
    return _join(t, labels, graph)


def _join(t: Timeline, labels: list[tuple[str, str, float]], graph: list[str]) -> tuple[str, str]:
    v, a, length = labels[0]
    for i, (vi, ai, di) in enumerate(labels[1:], 1):
        tr = t.video[i].transition
        if tr:
            offset = length - tr.duration
            graph.append(
                f"[{v}][{vi}]xfade=transition={tr.type}:duration={tr.duration:g}:"
                f"offset={offset:.3f}[vx{i}]"
            )
            graph.append(f"[{a}][{ai}]acrossfade=d={tr.duration:g}[ax{i}]")
            length += di - tr.duration
        else:
            graph.append(f"[{v}][{a}][{vi}][{ai}]concat=n=2:v=1:a=1[vx{i}][ax{i}]")
            length += di
        v, a = f"vx{i}", f"ax{i}"
    return v, a


def _overlays(
    t: Timeline, assets: dict[str, dict[str, Any]], graph: list[str], add_input: Any, vlabel: str
) -> str:
    for i, o in enumerate(t.overlays):
        k = add_input(assets[o.asset_id]["path"], loop_for=o.end)
        x, y = POSITIONS[o.position]
        graph.append(f"[{k}:v]scale={o.width}:-2,format=rgba[ov{i}]")
        graph.append(
            f"[{vlabel}][ov{i}]overlay={x}:{y}:eof_action=pass:"
            f"enable='between(t,{o.start:.3f},{o.end:.3f})'[vo{i}]"
        )
        vlabel = f"vo{i}"
    return vlabel


def _audio_track(
    t: Timeline, assets: dict[str, dict[str, Any]], graph: list[str], add_input: Any, alabel: str
) -> str:
    if not t.audio:
        return alabel
    mixed = [f"[{alabel}]"]
    for i, clip in enumerate(t.audio):
        info = assets[clip.asset_id]
        k = add_input(info["path"])
        length = _audio_len(clip, info)
        chain = [
            f"atrim=start={clip.in_s:.3f}:end={clip.in_s + length:.3f}",
            "asetpts=PTS-STARTPTS",
            f"volume={clip.volume:g}",
        ]
        if clip.fade_in:
            chain.append(f"afade=t=in:st=0:d={clip.fade_in:g}")
        if clip.fade_out:
            chain.append(
                f"afade=t=out:st={max(0.0, length - clip.fade_out):.3f}:d={clip.fade_out:g}"
            )
        delay = round(clip.start * 1000)
        chain += [
            f"adelay={delay}|{delay}",
            "aresample=48000",
            "aformat=sample_fmts=fltp:channel_layouts=stereo",
        ]
        graph.append(f"[{k}:a]{','.join(chain)}[aa{i}]")
        mixed.append(f"[aa{i}]")
    graph.append(f"{''.join(mixed)}amix=inputs={len(mixed)}:duration=first:normalize=0[amix]")
    return "amix"
