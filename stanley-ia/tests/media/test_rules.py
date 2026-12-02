"""STANLEY MEDIA sin ffmpeg: formatos, política, planificación, marca, investigación, guiones,
SEO, subtítulos, idiomas, analítica, monetización y proveedores."""

from __future__ import annotations

from datetime import date

import pytest

from stanley.media import analytics, brand, multilang, providers, repurpose, research, scripts, seo
from stanley.media import monetization as money
from stanley.media import subtitles as subs
from stanley.media.formats import FormatError, safe_name, safe_stem, sniff
from stanley.media.planner import Frequency, allowed_transitions, suggest_slots
from stanley.media.tools import Toolbox
from stanley.security.commands import CommandPolicy, ffmpeg_violation


def test_formats_are_identified_by_content() -> None:
    assert sniff(b"\x89PNG\r\n\x1a\n" + b"0" * 20, "x.jpg").ext == ".png"  # manda el contenido
    assert sniff(b"\x00\x00\x00\x18ftypmp42" + b"0" * 20, "v.mp4").kind == "video"
    assert sniff(b"RIFF\x00\x00\x00\x00WAVEfmt ", "a.wav").kind == "audio"
    assert sniff(b"1\n00:00:01,000 --> 00:00:02,000\nHola\n", "s.srt").kind == "subtitle"
    assert sniff(b"WEBVTT\n\n", "notas.txt").ext == ".vtt"
    for data, name in [
        (b"<svg onload=alert(1)>", "x.svg"),
        (b"<svg/>", "x.txt"),
        (b"%PDF-1.7", "x.txt"),
        (b"MZ\x90\x00", "x.mp4"),
        (b"hola", "x.exe"),
        (b"", "x.txt"),
    ]:
        with pytest.raises(FormatError):
            sniff(data, name)
    assert safe_stem("../../etc/mi vídeo (v2).mp4") == "mi-video-v2"
    assert safe_name("C:\\x\\foto.PNG", sniff(b"\x89PNG\r\n\x1a\n", "f.png")) == "foto.png"


@pytest.mark.parametrize(
    "args",
    [
        ["-i", "https://x/a.mp4", "o.mp4"],
        ["-i", "srt://h:9000", "o.mp4"],
        ["-i", "/etc/passwd", "o.mp4"],
        ["-i", "C:\\Windows\\x.mp4", "o.mp4"],
        ["-i", "a/../../x.mp4", "o.mp4"],
        ["-i", "a.mp4", "-vf", "subtitles=/etc/passwd", "o.mp4"],
        ["-i", "a.mp4", "-vf", "movie=x.mp4[m];[in][m]overlay", "o.mp4"],
        ["-f", "lavfi", "-i", "movie=x.mp4", "o.mp4"],
        ["-f", "concat", "-i", "list.txt", "o.mp4"],
        ["-i", "a.mp4", "-f", "mp4", "pipe:1"],
        ["-i", "file:a.mp4", "o.mp4"],
        ["-i", "a.mp4", "-filter_complex_script", "f.txt", "o.mp4"],
        ["-i", "a.mp4", "-/vf", "f.txt", "o.mp4"],
        ["-i", "a.mp4", "-af", "asendcmd=f=c.txt,volume", "o.mp4"],
    ],
)
def test_ffmpeg_policy_blocks_network_files_and_code(args: list[str]) -> None:
    assert ffmpeg_violation(args)
    assert not CommandPolicy().evaluate(["ffmpeg", *args]).allowed


def test_ffmpeg_policy_allows_project_work() -> None:
    allowed = [
        ["-i", "movie.mp4", "o.mp4"],
        ["-i", "a.mp4", "-vf", "subtitles=s.srt:force_style='FontName=DejaVu Sans'", "o.mp4"],
        ["-i", "a.mp4", "-vf", "drawtext=textfile=t.txt:x=(w-text_w)/2:y=h/10", "o.mp4"],
        ["-f", "lavfi", "-i", "flite=textfile=t.txt:voice=slt", "o.wav"],
        ["-i", "a.wav", "-af", "silencedetect=noise=-35dB:d=0.4", "-f", "null", "-"],
    ]
    for args in allowed:
        decision = CommandPolicy().evaluate(["ffmpeg", *args])
        assert decision.allowed, decision.reason
        assert decision.level == 1


def test_content_states_and_calendar() -> None:
    assert allowed_transitions("idea") == ["planning", "failed"]
    assert "published" in allowed_transitions("ready")
    assert "published" not in allowed_transitions("review")
    assert allowed_transitions("published") == []
    assert "idea" in allowed_transitions("failed")
    slots = suggest_slots(
        Frequency(per_week=3, time="18:00", timezone="Europe/Madrid"), date(2026, 3, 23), 14
    )
    assert len(slots) == 6
    assert slots[0].endswith("17:00:00+00:00")  # 18:00 en Madrid (invierno) = 17:00 UTC
    assert slots[-1].endswith("16:00:00+00:00")  # tras el cambio de hora del 29 de marzo
    with pytest.raises(ValueError, match="Zona horaria"):
        Frequency(timezone="Marte/Olympus")


def test_brand_contrast_matches_wcag() -> None:
    assert brand.contrast("#FFFFFF", "#000000") == pytest.approx(21.0)
    assert brand.contrast("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.01)
    assert brand.rating(4.48, large_text=False) == "insuficiente"
    assert brand.rating(4.48) == "AA"  # texto grande (≥ 3:1)
    with pytest.raises(ValueError, match="RRGGBB"):
        brand.BrandIn(name="x", palette=["red"])


def test_research_audience_and_competitors_use_real_input() -> None:
    q = research.audience_questions(
        "¿Cómo instalo Ollama?\nGran vídeo\n¿cómo instalo ollama?\n¿Sirve sin GPU?"
    )
    assert q["questions"] == 3
    assert q["top_questions"][0] == {"question": "cómo instalo ollama?", "times": 2}
    rows = research.parse_competitor_csv(b'title,channel,views\nA,c,100\nB,c,"1,000"\nC,d,no\n')
    assert [r["views"] for r in rows] == [100, 1000]
    assert research.competitor_analysis([])["videos"] == 0
    with pytest.raises(ValueError, match="URL"):
        research.SourceIn(title="x y", url="javascript:alert(1)")


def _facts() -> dict[str, dict[str, object]]:
    source = {"title": "Documentación", "published": "2025"}
    return {
        "ok": {
            "id": "ok",
            "text": "Un hecho comprobado",
            "verification": "verificado",
            "source": source,
        },
        "pend": {
            "id": "pend",
            "text": "Sin verificar",
            "verification": "pendiente",
            "source": source,
        },
    }


def test_script_structure_budget_and_fact_hook() -> None:
    data = scripts.ScriptIn(
        format="youtube",
        title="Mi vídeo",
        hook="fact",
        fact_ids=["ok"],
        target_seconds=60,
        points=[{"heading": "Uno", "text": "palabra " * 50}],
        cta="Suscríbete",
    )
    s = scripts.build(data, _facts())
    assert [x["type"] for x in s["sections"]] == ["hook", "intro", "section", "conclusion", "cta"]
    assert "Documentación, 2025" in s["sections"][0]["text"]
    assert s["sections"][0]["sources"] == ["ok"]
    assert s["sections"][2]["seconds_est"] == 20.0  # 50 palabras a 150 ppm
    assert any("Faltan" in w for w in s["warnings"])  # no se rellena: se avisa
    unverified = scripts.build(data.model_copy(update={"fact_ids": ["pend"]}), _facts())
    assert unverified["sections"][0]["sources"] == []
    assert any("descartado" in w for w in unverified["warnings"])
    empty = scripts.build(data.model_copy(update={"points": [scripts.Point(heading="Vacío")]}), {})
    assert any("no tiene texto" in w for w in empty["warnings"])
    assert scripts.calibrated_wpm("palabra " * 150, 60) == 150
    with pytest.raises(scripts.ScriptError, match="Formato"):
        scripts.build(data.model_copy(update={"format": "telegrama"}), {})


def test_seo_checks_declare_their_basis() -> None:
    title = seo.title_checks("x" * 101, ["ollama"], "youtube")
    assert {c["status"] for c in title if c["check"] == "longitud del título"} == {"fail"}
    assert next(c for c in title if c["check"] == "longitud del título")["basis"] == seo.RULE
    chapters = seo.chapter_checks("00:00 A\n00:05 B\n01:00 C", "youtube", 300)
    assert chapters[0]["status"] == "fail"
    assert "menos de 10 s" in chapters[0]["detail"]
    beyond = seo.chapter_checks("00:00 A\n00:20 B\n01:00 C", "youtube", 30)
    assert "posteriores al final" in beyond[0]["detail"]
    assert seo.tag_checks(["a" * 300, "b" * 300], "youtube")[0]["status"] == "fail"
    thumb = seo.thumbnail_checks(
        {"width": 600, "height": 338}, 3_000_000, "youtube", colors=("#FFFFFF", "#FFFF00")
    )
    assert [c["status"] for c in thumb] == ["fail", "fail", "fail"]


def test_subtitles_parse_validate_and_sync() -> None:
    cues = subs.parse(
        "1\n00:00:01,000 --> 00:00:03,500\n<i>Hola</i>\n\n2\n00:00:03,000 --> 00:00:04,000\nAdiós\n"
    )
    assert cues[0] == {"start": 1.0, "end": 3.5, "text": "Hola"}
    assert subs.validate(cues) == ["#1 y #2 se solapan"]
    assert subs.parse(subs.to_vtt(cues)) == cues
    assert subs.parse(subs.to_srt(cues)) == cues
    with pytest.raises(subs.SubtitleError):
        subs.parse("no es un subtítulo")
    synced = subs.from_narration(
        ["Primer párrafo largo con texto.", "Segundo."],
        10,
        [{"start": 6.0, "end": 6.8, "duration": 0.8}],
    )
    assert synced[0]["start"] == 0
    assert synced[-1]["start"] == 6.8  # el segundo párrafo empieza al acabar el silencio
    assert synced[-1]["end"] == 10
    assert subs.parse_silences(
        "silence_start: 1.5\nsilence_end: 2.25 | silence_duration: 0.75"
    ) == [{"start": 1.5, "end": 2.25, "duration": 0.75}]


def test_multilingual_checks() -> None:
    points = multilang.adaptation_points("Cuesta 20 € y es pan comido; 3 km; 03/04/2025")
    assert {p["kind"] for p in points} == {"moneda", "expresión", "unidad", "fecha"}
    problems = multilang.glossary_check("Open the router", [{"term": "STANLEY"}], "Abre STANLEY")
    assert problems == [
        {"term": "STANLEY", "expected": "STANLEY", "issue": "no aparece como se fijó"}
    ]
    fast = multilang.subtitle_readability([{"start": 0, "end": 1, "text": "x" * 40}])
    assert fast["too_fast"][0]["cps"] == 40


def test_analytics_import_and_analysis() -> None:
    raw = (
        b"Content,Video title,Video publish time,Views,Impressions,"
        b"Impressions click-through rate (%),"
        b"Average percentage viewed (%),Average view duration\n"
        b"Total,,,10,10,1,1,0:01:00\n"
        b'a,A,"Mar 4, 2025",100,1000,6.0,40,0:02:30\n'
        b'b,B,"Mar 5, 2025",50,1000,2.0,20,1:00\n'
        b'c,C,"Mar 6, 2025",80,1000,5.0,42,0:03:00\n'
    )
    parsed = analytics.parse_export(raw)
    assert parsed["skipped_total_rows"] == 1
    assert parsed["rows"][0]["values"]["avg_view_duration_s"] == 150.0
    result = analytics.analyze(parsed["rows"])
    assert result["totals"]["views"] == 230
    assert result["top_by_views"][0]["title"] == "A"
    assert result["retention"]["below_75pct_of_median"] == [{"title": "B", "avg_pct_viewed": 20.0}]
    assert all("evidence" in r for r in result["recommendations"])
    with pytest.raises(analytics.AnalyticsError):
        analytics.parse_export(b"foo,bar\n1,2\n")


def test_monetization_never_mixes_currencies() -> None:
    entries = [
        {
            "date": "2025-01-01",
            "kind": "income",
            "category": "afiliados",
            "amount": 10,
            "currency": "EUR",
        },
        {
            "date": "2025-01-02",
            "kind": "income",
            "category": "patrocinio",
            "amount": 5,
            "currency": "USD",
        },
        {
            "date": "2025-01-03",
            "kind": "expense",
            "category": "software",
            "amount": 4,
            "currency": "EUR",
        },
    ]
    summary = money.summarize(entries)
    assert summary["by_currency"] == {
        "EUR": {"income": 10, "expense": 4, "net": 6},
        "USD": {"income": 5, "expense": 0, "net": 5},
    }
    progress = money.youtube_progress({"subscribers": 600})
    first = progress["tiers"][0]["requirements"][0]
    assert first["status"] == "cumplido"
    assert progress["tiers"][1]["requirements"][0]["status"] == "pendiente"
    assert progress["tiers"][0]["one_of"][0]["status"] == "sin datos"
    assert "no verificado" in progress["verification"]
    with pytest.raises(ValueError, match="Categoría"):
        money.LedgerIn(
            date="2025-01-01", kind="income", category="lotería", amount=1, currency="EUR"
        )


def test_providers_never_claim_unimplemented_integrations() -> None:
    no_tools = Toolbox()
    states = {p["id"]: p for p in providers.status(no_tools, {"STANLEY_OPENAI_API_KEY": "x"})}
    assert states["flite"]["status"] == "unavailable"
    assert states["openai_images"]["status"] == "not_implemented"
    assert "Credencial presente" in states["openai_images"]["detail"]
    assert all(p["status"] != "available" for k, p in states.items() if k != "flite")
    assert not no_tools.has("video_edit")
    assert no_tools.missing("video_edit") == ["ffmpeg/ffprobe"]


def test_repurpose_caption_and_segments() -> None:
    cap = repurpose.caption("Título", "x" * 500, ["ia", "#ollama"], "Sígueme", "x")
    assert cap["chars"] <= 280
    assert cap["truncated"]
    assert cap["hashtags"] == ["#ia", "#ollama"]
    segs = repurpose.segments_from_script(
        [
            {"type": "section", "seconds_est": 70, "text": "", "heading": "L"},
            {"type": "section", "seconds_est": 20, "text": "t", "heading": "C"},
        ],
        60,
    )
    assert segs == [{"start": 70.0, "end": 90.0, "title": "C", "text": "t"}]
    with pytest.raises(repurpose.RepurposeError, match="máximo"):
        repurpose.clip_timeline(
            {"start": 0, "end": 200}, "a", "youtube_shorts", hook="h", cta="", subtitle_id=None
        )
