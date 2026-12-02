"""Procesamiento real con ffmpeg: operaciones y render de líneas de tiempo, comprobados con
ffprobe. Cada lista de argumentos pasa además por la política de comandos."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from stanley.media import ops
from stanley.media import subtitles as subs
from stanley.media import timeline as tl
from stanley.media.studio import HEAVY_LIMITS
from stanley.media.tools import toolbox
from stanley.security.commands import CommandPolicy

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="requiere ffmpeg instalado")


def _ff(cwd: Path, args: list[str], loglevel: str = "error") -> str:
    argv = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", loglevel, "-y", *args]
    decision = CommandPolicy().evaluate(argv)
    assert decision.allowed, decision.reason
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr[-800:]
    return done.stderr


def _probe(path: Path) -> dict[str, Any]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(out.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    return {
        "duration": float(data["format"].get("duration", 0)),
        "size": (video.get("width"), video.get("height")),
        "audio": any(s["codec_type"] == "audio" for s in data["streams"]),
    }


@pytest.fixture(scope="module")
def work(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("media")
    _ff(
        d,
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc=d=6:s=640x360:r=25",
            "-f",
            "lavfi",
            "-i",
            "sine=d=6",
            "-shortest",
            "-pix_fmt",
            "yuv420p",
            "v.mp4",
        ],
    )
    _ff(d, ["-f", "lavfi", "-i", "smptebars=d=3:s=320x240:r=25", "-pix_fmt", "yuv420p", "mute.mp4"])
    _ff(d, ["-f", "lavfi", "-i", "testsrc2=s=400x400", "-frames:v", "1", "logo.png"])
    _ff(d, ["-f", "lavfi", "-i", "sine=f=500:d=4", "voz.wav"])
    (d / "t.txt").write_text("Título con acentos: ¿qué tal?", encoding="utf-8")
    font = toolbox().font_file()
    assert font is not None, "no se encontró ninguna fuente en el sistema"
    shutil.copyfile(font, d / "fuente.ttf")  # ruta relativa: igual en Linux, Windows y macOS
    (d / "s.srt").write_text("1\n00:00:00,500 --> 00:00:02,000\nSubtítulo\n\n", encoding="utf-8")
    return d


def test_video_operations(work: Path) -> None:
    _ff(work, ops.cut("v.mp4", "cut.mp4", 1.0, 3.5))
    assert _probe(work / "cut.mp4")["duration"] == pytest.approx(2.5, abs=0.1)
    _ff(work, ops.reframe("v.mp4", "v916.mp4", 1080, 1920, "blur"))
    assert _probe(work / "v916.mp4")["size"] == (1080, 1920)
    _ff(work, ops.reframe("v.mp4", "sq.mp4", 720, 720, "contain"))
    assert _probe(work / "sq.mp4")["size"] == (720, 720)
    _ff(work, ops.speed("v.mp4", "slow.mp4", 0.5))
    assert _probe(work / "slow.mp4")["duration"] == pytest.approx(12, abs=0.2)
    _ff(work, ops.burn_subtitles("v.mp4", "s.srt", "subs.mp4", font=None, fontsdir="."))
    assert _probe(work / "subs.mp4")["audio"]
    _ff(work, ops.frame("v.mp4", "f.png", 2))
    assert _probe(work / "f.png")["size"] == (640, 360)


def test_audio_operations_and_silences(work: Path) -> None:
    _ff(work, ops.extract_audio("v.mp4", "a.wav"))
    _ff(work, ops.normalize("a.wav", "n.mp3"))
    _ff(work, ops.denoise("a.wav", "d.ogg"))
    _ff(work, ops.trim_audio("a.wav", "t.m4a", 1, 2.5))
    assert _probe(work / "t.m4a")["duration"] == pytest.approx(1.5, abs=0.1)
    _ff(work, ops.concat_audio(["voz.wav", "voz.wav"], "two.wav"))
    with pytest.raises(ops.OpError):
        ops.audio_out("x.exe")
    silence = work / "gap.wav"
    _ff(
        work,
        [
            "-f",
            "lavfi",
            "-i",
            "sine=d=1",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=d=1",
            "-filter_complex",
            "[0][1][2]concat=n=3:v=0:a=1",
            silence.name,
        ],
    )
    found = subs.parse_silences(_ff(work, ops.silence_detect(silence.name), loglevel="info"))
    assert len(found) == 1
    assert found[0]["start"] == pytest.approx(1.0, abs=0.1)
    assert found[0]["end"] == pytest.approx(2.0, abs=0.1)


@pytest.mark.skipif(
    not toolbox().has("local_tts"), reason="el ffmpeg instalado no incluye libflite"
)
def test_local_voice(work: Path) -> None:
    (work / "n.txt").write_text("This is a local voice test.", encoding="utf-8")
    _ff(work, ops.tts_flite("n.txt", "n.wav", "slt", pause_s=0.5))
    first = _probe(work / "n.wav")["duration"]
    assert first > 1
    _ff(work, ops.voice_shape("n.wav", "fast.wav", rate=2.0))
    assert _probe(work / "fast.wav")["duration"] == pytest.approx(first / 2, rel=0.1)


def test_thumbnail_composition(work: Path) -> None:
    _ff(
        work,
        ops.thumbnail(
            "th.png",
            width=1280,
            height=720,
            background="#101828",
            textfile="t.txt",
            font=None,
            fontfile="fuente.ttf",
            text_color="#FFFFFF",
            text_size=80,
            image="logo.png",
            darken=0.3,
            box="#000000",
        ),
    )
    assert _probe(work / "th.png")["size"] == (1280, 720)
    with pytest.raises(ops.OpError):
        ops.color("rojo")


def _assets() -> dict[str, dict[str, Any]]:
    return {
        "V": {
            "name": "v.mp4",
            "kind": "video",
            "path": "v.mp4",
            "license": "propia",
            "meta": {"duration_s": 6.0, "acodec": "aac"},
        },
        "M": {
            "name": "mute.mp4",
            "kind": "video",
            "path": "mute.mp4",
            "license": "propia",
            "meta": {"duration_s": 3.0},
        },
        "L": {
            "name": "logo.png",
            "kind": "image",
            "path": "logo.png",
            "license": "propia",
            "meta": {},
        },
        "A": {
            "name": "voz.wav",
            "kind": "audio",
            "path": "voz.wav",
            "license": "desconocida",
            "meta": {"duration_s": 4.0, "acodec": "pcm"},
        },
    }


def test_timeline_render_has_exact_duration(work: Path) -> None:
    t = tl.Timeline(
        width=640,
        height=360,
        fps=25,
        video=[
            {"asset_id": "V", "in_s": 1, "out_s": 5},
            {"asset_id": "M", "transition": {"type": "fade", "duration": 0.5}, "fit": "contain"},
            {"asset_id": "L", "duration_s": 2, "fit": "blur"},
        ],
        overlays=[{"asset_id": "L", "start": 0, "end": 2, "width": 80}],
        texts=[{"text": "x", "start": 0, "end": 1}],
        audio=[{"asset_id": "A", "start": 0.5}],
        subtitles={"subtitle_id": "s", "burn": True},
    )
    args, info = tl.build(
        t,
        _assets(),
        "out.mp4",
        textfiles=["t.txt"],
        subtitle_file="s.srt",
        fontfile="fuente.ttf",
        fontsdir=".",
    )
    assert info["total_s"] == 8.5  # 4 + 3 − 0,5 + 2
    assert info["clip_starts"] == [0.0, 3.5, 6.5]
    _ff(work, args)
    result = _probe(work / "out.mp4")
    assert result["duration"] == pytest.approx(8.5, abs=0.1)
    assert result["size"] == (640, 360)
    assert result["audio"]
    preview, _ = tl.build(t, _assets(), "prev.mp4", textfiles=["t.txt"], preview=True)
    _ff(work, preview)
    assert _probe(work / "prev.mp4")["size"] == (640, 360)  # 360p ya es la altura de vista previa


def test_timeline_rejects_invalid_plans() -> None:
    assets = _assets()
    with pytest.raises(tl.TimelineError, match="supera su duración"):
        tl.plan(tl.Timeline(video=[{"asset_id": "V", "out_s": 9}]), assets)
    music = tl.Timeline(video=[{"asset_id": "V"}], audio=[{"asset_id": "A", "role": "music"}])
    assert any("licencia" in p for p in tl.plan(music, assets)["problems"])
    with pytest.raises(tl.TimelineError, match="inexistentes"):
        tl.plan(tl.Timeline(video=[{"asset_id": "X"}]), assets)
    with pytest.raises(ValueError, match="pares"):
        tl.Timeline(width=641)
    first = tl.Timeline(video=[{"asset_id": "V", "transition": {"type": "fade"}}])
    assert "primer clip" in tl.plan(first, assets)["problems"][0]


@pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_DATA solo existe en POSIX")
def test_render_fits_the_sandbox_memory_limit(work: Path) -> None:
    """Regresión: con 6 entradas y transiciones, ffmpeg sin límite de hilos superaba 1 GB de
    memoria reservada (RLIMIT_DATA del sandbox) con solo ~400 MB en uso."""
    import resource

    _ff(
        work,
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=d=10:s=640x360:r=25",
            "-f",
            "lavfi",
            "-i",
            "sine=d=10",
            "-shortest",
            "-pix_fmt",
            "yuv420p",
            "long.mp4",
        ],
    )
    _ff(work, ["-f", "lavfi", "-i", "anoisesrc=d=40:a=0.03", "music.mp3"])
    assets = _assets() | {
        "LONG": {
            "name": "long.mp4",
            "kind": "video",
            "path": "long.mp4",
            "license": "propia",
            "meta": {"duration_s": 10.0, "acodec": "aac"},
        },
        "MUS": {
            "name": "music.mp3",
            "kind": "audio",
            "path": "music.mp3",
            "license": "cc0",
            "meta": {"duration_s": 40.0, "acodec": "mp3"},
        },
    }
    t = tl.Timeline(
        width=1280,
        height=720,
        fps=30,
        video=[
            {"asset_id": "LONG"},
            {"asset_id": "LONG", "transition": {"type": "fade", "duration": 0.5}},
            {
                "asset_id": "L",
                "duration_s": 25,
                "fit": "contain",
                "transition": {"type": "dissolve", "duration": 1},
            },
        ],
        overlays=[{"asset_id": "L", "start": 0, "end": 4, "width": 200}],
        texts=[{"text": "x", "start": 0, "end": 3}],
        audio=[{"asset_id": "A"}, {"asset_id": "MUS", "role": "music", "volume": 0.2}],
    )
    args, info = tl.build(t, assets, "big.mp4", textfiles=["t.txt"], fontfile="fuente.ttf")
    assert info["total_s"] == 43.5
    # Los hilos quedan acotados: cada decodificador, el grafo de filtros y el codificador.
    graph = args.index("-filter_complex_threads")
    decoders = [args[i + 1] for i, a in enumerate(args[:graph]) if a == "-threads"]
    assert decoders == [str(tl.DECODER_THREADS)] * args.count("-i")
    assert args[graph + 1] == str(tl.DECODER_THREADS)
    assert args[args.index("-threads", graph) + 1] == str(tl.ENCODER_THREADS)

    # El render cabe en el límite real que el estudio da a los trabajos pesados.
    budget = HEAVY_LIMITS["memory_mb"] * 1024 * 1024

    def limit() -> None:
        resource.setrlimit(resource.RLIMIT_DATA, (budget, budget))

    argv = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *args]
    done = subprocess.run(
        argv, cwd=work, capture_output=True, text=True, preexec_fn=limit, check=False
    )
    assert done.returncode == 0, done.stderr[-500:]
    assert _probe(work / "big.mp4")["duration"] == pytest.approx(43.5, abs=0.1)
