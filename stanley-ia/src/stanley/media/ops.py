"""Operaciones multimedia: **argumentos** de ffmpeg construidos por el código.

Reglas que cumplen todas:
- son listas de argumentos, nunca texto de shell;
- usan rutas relativas a la carpeta del proyecto, que es el directorio de trabajo de la tarea
  del COMPUTER ENGINE;
- el texto que aparece en pantalla se pasa con ``textfile=`` (un archivo relativo). Así
  ningún texto del usuario se interpreta como parte de un filtro;
- la salida es siempre un archivo nuevo: los originales no se tocan.

Las funciones devuelven los argumentos que van detrás de ``ffmpeg -y``.
"""

from __future__ import annotations

from typing import Any

VIDEO = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
AUDIO = ["-c:a", "aac", "-b:a", "160k"]
FASTSTART = ["-movflags", "+faststart"]
AUDIO_CODECS = {
    ".mp3": ["-c:a", "libmp3lame", "-q:a", "2"],
    ".wav": ["-c:a", "pcm_s16le"],
    ".m4a": ["-c:a", "aac", "-b:a", "192k"],
    ".ogg": ["-c:a", "libopus", "-b:a", "128k"],
    ".flac": ["-c:a", "flac"],
}


class OpError(ValueError):
    pass


def color(hex_color: str) -> str:
    """#RRGGBB → 0xRRGGBB (formato de color de ffmpeg)."""
    value = hex_color.strip().lstrip("#")
    if len(value) != 6 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise OpError(f"Color no válido: {hex_color}")
    return f"0x{value.upper()}"


def atempo_chain(factor: float) -> str:
    """``atempo`` admite 0,5–2,0 por filtro: se encadenan para otros factores."""
    if not 0.25 <= factor <= 4:
        raise OpError("La velocidad debe estar entre 0,25× y 4×")
    parts = []
    while factor > 2.0:
        parts.append(2.0)
        factor /= 2.0
    while factor < 0.5:
        parts.append(0.5)
        factor /= 0.5
    parts.append(factor)
    return ",".join(f"atempo={p:.6g}" for p in parts)


def fit_filter(width: int, height: int, mode: str, pad_color: str = "#000000") -> str:
    """Encaja en ``width×height``: ``cover`` (recorta), ``contain`` (bandas) o ``blur``."""
    if mode == "cover":
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1"
        )
    if mode == "contain":
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={color(pad_color)},setsar=1"
        )
    raise OpError("Modo de encaje: cover, contain o blur")


def blur_fit(label_in: str, label_out: str, width: int, height: int) -> str:
    """Fondo desenfocado con la imagen completa encima (vertical a partir de horizontal)."""
    return (
        f"[{label_in}]split[bf_a][bf_b];"
        f"[bf_a]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},boxblur=20:2[bf_bg];"
        f"[bf_b]scale={width}:{height}:force_original_aspect_ratio=decrease[bf_fg];"
        f"[bf_bg][bf_fg]overlay=(W-w)/2:(H-h)/2,setsar=1[{label_out}]"
    )


def drawtext(
    textfile: str,
    *,
    font: str | None,
    size: int,
    fontcolor: str,
    position: str = "bottom",
    box: str | None = None,
    start: float | None = None,
    end: float | None = None,
    border: int = 0,
    fontfile: str | None = None,
) -> str:
    positions = {
        "top": ("(w-text_w)/2", "h*0.08"),
        "center": ("(w-text_w)/2", "(h-text_h)/2"),
        "bottom": ("(w-text_w)/2", "h-text_h-h*0.08"),
        "left": ("w*0.06", "(h-text_h)/2"),
    }
    if position not in positions:
        raise OpError(f"Posición del texto: {sorted(positions)}")
    x, y = positions[position]
    parts = [f"textfile={textfile}", f"fontsize={size}", f"fontcolor={color(fontcolor)}"]
    if fontfile:  # fuente copiada en el proyecto, con ruta relativa (vale en cualquier sistema)
        parts.append(f"fontfile={fontfile}")
    elif font:
        parts.append(f"font='{font}'")
    parts += [f"x={x}", f"y={y}", "line_spacing=8"]
    if box:
        parts += ["box=1", f"boxcolor={color(box)}@0.6", "boxborderw=24"]
    if border:
        parts += [f"borderw={border}", "bordercolor=0x000000@0.8"]
    if start is not None and end is not None:
        parts.append(f"enable='between(t,{start:.3f},{end:.3f})'")
    return "drawtext=" + ":".join(parts)


# --- vídeo ---------------------------------------------------------------------------------------
def cut(src: str, out: str, start: float, end: float, has_audio: bool = True) -> list[str]:
    if end <= start:
        raise OpError("El final del corte debe ser posterior al inicio")
    audio = AUDIO if has_audio else ["-an"]
    return [
        "-ss",
        f"{start:.3f}",
        "-i",
        src,
        "-t",
        f"{end - start:.3f}",
        *VIDEO,
        *audio,
        *FASTSTART,
        out,
    ]


def reframe(src: str, out: str, width: int, height: int, mode: str = "cover") -> list[str]:
    if mode == "blur":
        graph = blur_fit("0:v", "v", width, height)
        return [
            "-i",
            src,
            "-filter_complex",
            graph,
            "-map",
            "[v]",
            "-map",
            "0:a?",
            *VIDEO,
            *AUDIO,
            *FASTSTART,
            out,
        ]
    return [
        "-i",
        src,
        "-vf",
        fit_filter(width, height, mode),
        *VIDEO,
        "-c:a",
        "copy",
        *FASTSTART,
        out,
    ]


def speed(src: str, out: str, factor: float, has_audio: bool = True) -> list[str]:
    video = f"setpts=PTS/{factor:.6g}"
    if not has_audio:
        return ["-i", src, "-vf", video, "-an", *VIDEO, *FASTSTART, out]
    return [
        "-i",
        src,
        "-filter_complex",
        f"[0:v]{video}[v];[0:a]{atempo_chain(factor)}[a]",
        "-map",
        "[v]",
        "-map",
        "[a]",
        *VIDEO,
        *AUDIO,
        *FASTSTART,
        out,
    ]


def burn_subtitles(
    src: str,
    srt: str,
    out: str,
    *,
    font: str | None,
    size: int = 18,
    primary: str = "#FFFFFF",
    outline: str = "#000000",
    fontsdir: str | None = None,
) -> list[str]:
    style = [
        f"FontSize={size}",
        f"PrimaryColour={_ass_color(primary)}",
        f"OutlineColour={_ass_color(outline)}",
        "BorderStyle=1",
        "Outline=2",
        "MarginV=40",
    ]
    if font:
        style.insert(0, f"FontName={font}")
    fonts = f":fontsdir={fontsdir}" if fontsdir else ""
    vf = f"subtitles={srt}{fonts}:force_style='{','.join(style)}'"
    return ["-i", src, "-vf", vf, *VIDEO, "-c:a", "copy", *FASTSTART, out]


def _ass_color(hex_color: str) -> str:
    """#RRGGBB → &H00BBGGRR (los colores ASS van en orden inverso)."""
    value = color(hex_color)[2:]
    return f"&H00{value[4:6]}{value[2:4]}{value[0:2]}"


def frame(src: str, out: str, at: float) -> list[str]:
    return ["-ss", f"{at:.3f}", "-i", src, "-frames:v", "1", "-q:v", "2", out]


# --- audio ---------------------------------------------------------------------------------------
def audio_out(out: str) -> list[str]:
    ext = out[out.rfind(".") :].lower()
    if ext not in AUDIO_CODECS:
        raise OpError(f"Formato de audio de salida no admitido: {ext}")
    return [*AUDIO_CODECS[ext], out]


def extract_audio(src: str, out: str) -> list[str]:
    return ["-i", src, "-vn", *audio_out(out)]


def convert_audio(src: str, out: str) -> list[str]:
    return ["-i", src, "-vn", *audio_out(out)]


def normalize(src: str, out: str, lufs: float = -16.0) -> list[str]:
    """EBU R128 (una pasada): sonoridad integrada objetivo y pico verdadero −1,5 dBTP."""
    if not -30 <= lufs <= -5:
        raise OpError("La sonoridad objetivo debe estar entre −30 y −5 LUFS")
    return [
        "-i",
        src,
        "-vn",
        "-af",
        f"loudnorm=I={lufs:g}:TP=-1.5:LRA=11",
        "-ar",
        "48000",
        *audio_out(out),
    ]


def denoise(src: str, out: str, strength: float = 12.0) -> list[str]:
    """Filtro paso alto (ruido grave) y reducción de ruido por FFT."""
    if not 1 <= strength <= 40:
        raise OpError("Intensidad de limpieza entre 1 y 40 dB")
    return ["-i", src, "-vn", "-af", f"highpass=f=80,afftdn=nr={strength:g}", *audio_out(out)]


def trim_audio(src: str, out: str, start: float, end: float) -> list[str]:
    if end <= start:
        raise OpError("El final debe ser posterior al inicio")
    return ["-ss", f"{start:.3f}", "-i", src, "-t", f"{end - start:.3f}", "-vn", *audio_out(out)]


def silence_detect(src: str, noise_db: float = -35, min_seconds: float = 0.35) -> list[str]:
    return [
        "-i",
        src,
        "-af",
        f"silencedetect=noise={noise_db:g}dB:d={min_seconds:g}",
        "-f",
        "null",
        "-",
    ]


def tts_flite(textfile: str, out: str, voice: str, pause_s: float = 0.0) -> list[str]:
    """Voz sintética local (libflite, voces en inglés). ``apad`` añade una pausa al final."""
    chain = "aresample=48000"
    if pause_s > 0:
        chain += f",apad=pad_dur={pause_s:g}"
    return [
        "-f",
        "lavfi",
        "-i",
        f"flite=textfile={textfile}:voice={voice}",
        "-af",
        chain,
        *audio_out(out),
    ]


def voice_shape(src: str, out: str, *, rate: float = 1.0, pitch: float = 1.0) -> list[str]:
    """Velocidad (sin cambiar el tono) y tono (sin cambiar la velocidad) de una narración."""
    if not 0.7 <= pitch <= 1.4:
        raise OpError("El tono debe estar entre 0,7 y 1,4")
    chain = []
    if pitch != 1.0:
        chain.append(f"asetrate=48000*{pitch:g},aresample=48000,{atempo_chain(1 / pitch)}")
    if rate != 1.0:
        chain.append(atempo_chain(rate))
    return ["-i", src, "-af", ",".join(chain) or "anull", *audio_out(out)]


def concat_audio(sources: list[str], out: str) -> list[str]:
    args: list[str] = []
    for src in sources:
        args += ["-i", src]
    inputs = "".join(f"[{i}:a]" for i in range(len(sources)))
    graph = f"{inputs}concat=n={len(sources)}:v=0:a=1[a]"
    return [*args, "-filter_complex", graph, "-map", "[a]", *audio_out(out)]


def waveform(src: str, out: str, width: int = 1200, height: int = 200) -> list[str]:
    return [
        "-i",
        src,
        "-filter_complex",
        f"showwavespic=s={width}x{height}:colors=0x4F8EF7",
        "-frames:v",
        "1",
        out,
    ]


# --- imagen (miniaturas) ---------------------------------------------------------------------
def thumbnail(
    out: str,
    *,
    width: int,
    height: int,
    background: str,
    textfile: str | None,
    font: str | None,
    text_color: str,
    text_size: int,
    position: str = "center",
    box: str | None = None,
    image: str | None = None,
    darken: float = 0.0,
    fontfile: str | None = None,
) -> list[str]:
    """Miniatura compuesta: fondo de color, imagen opcional (recortada), oscurecido y texto."""
    args = ["-f", "lavfi", "-i", f"color=c={color(background)}:s={width}x{height}:d=1"]
    chain = "[0:v]"
    graph = []
    if image:
        args += ["-i", image]
        graph.append(f"[1:v]{fit_filter(width, height, 'cover')}[img]")
        graph.append("[0:v][img]overlay=0:0[base]")
        chain = "[base]"
    steps = []
    if darken > 0:
        steps.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=black@{min(darken, 0.9):.2f}:t=fill")
    if textfile:
        steps.append(
            drawtext(
                textfile,
                font=font,
                size=text_size,
                fontcolor=text_color,
                position=position,
                box=box,
                border=0 if box else 3,
                fontfile=fontfile,
            )
        )
    graph.append(f"{chain}{','.join(steps) or 'null'}[out]")
    return [*args, "-filter_complex", ";".join(graph), "-map", "[out]", "-frames:v", "1", out]


def describe(args: list[str]) -> dict[str, Any]:
    return {"argv": ["ffmpeg", "-y", *args]}
