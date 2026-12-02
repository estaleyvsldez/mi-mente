"""STANLEY MEDIA por la API: flujo real con ffmpeg, permisos, derechos y honestidad."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from stanley.media.engine import MediaError
from stanley.media.planner import ContentIn
from stanley.media.tools import toolbox

from .conftest import API, data

M = f"{API}/media"
S = "X-Stanley-Session"
PASSWORD = "clave-de-pruebas-media-2026"  # noqa: S105  # pragma: allowlist secret
needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="requiere ffmpeg instalado"
)


def _project(client: TestClient, language: str = "en") -> str:
    body = {
        "name": "Canal de pruebas",
        "platforms": ["youtube"],
        "language": language,
        "frequency": {"per_week": 3, "timezone": "Europe/Madrid"},
    }
    return str(data(client.post(f"{M}/projects", json=body))["id"])


def _content(client: TestClient, pid: str, **extra: Any) -> str:
    body = {
        "title": "Install Ollama on Windows",
        "platform": "youtube",
        "format": "tutorial",
        "language": "en",
        "keywords": ["ollama"],
    } | extra
    return str(data(client.post(f"{M}/projects/{pid}/contents", json=body))["id"])


def _media(tmp: Path, name: str, args: list[str]) -> bytes:
    out = tmp / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(out)], check=True)
    return out.read_bytes()


def _upload(client: TestClient, pid: str, name: str, raw: bytes) -> dict[str, Any]:
    response = client.post(f"{M}/projects/{pid}/assets", params={"filename": name}, content=raw)
    assert response.status_code == 201, response.text
    return dict(data(response))


def _user(client: TestClient, username: str, role: str) -> dict[str, str]:
    user = data(
        client.post(
            f"{API}/users", json={"username": username, "display_name": username, "role": role}
        )
    )
    assert (
        client.post(
            f"{API}/security/users/{user['id']}/password", json={"password": PASSWORD}
        ).status_code
        == 200
    )
    return {
        S: data(
            client.post(f"{API}/auth/login", json={"username": username, "password": PASSWORD})
        )["token"]
    }


def test_status_reports_real_capabilities_and_pending_providers(client: TestClient) -> None:
    status = data(client.get(f"{M}/status"))
    providers = {p["id"]: p for p in status["providers"]}
    assert all(p["status"] != "available" for k, p in providers.items() if k != "flite")
    assert status["tools"]["ffmpeg"] == (shutil.which("ffmpeg") is not None)
    assert status["text_model"]["available"] is False
    assert any("publicado" in n for n in status["notes"])


def test_planner_states_need_evidence_to_publish(client: TestClient) -> None:
    pid = _project(client)
    cid = _content(client, pid, scheduled_at="2026-12-10T17:00:00Z")
    bad = client.post(f"{M}/contents/{cid}/status", json={"to": "ready"})
    assert bad.status_code == 409  # no se salta el flujo
    for to in ("planning", "research", "scripting", "production", "editing", "review", "ready"):
        assert client.post(f"{M}/contents/{cid}/status", json={"to": to}).status_code == 200
    fake = client.post(
        f"{M}/contents/{cid}/status",
        json={"to": "published", "evidence": {"kind": "manual", "url": "no-url"}},
    )
    assert fake.status_code == 409
    real = client.post(
        f"{M}/contents/{cid}/status",
        json={"to": "published", "evidence": {"kind": "manual", "url": "https://example.com/v/1"}},
    )
    assert data(real)["status"] == "published"
    history = data(client.get(f"{M}/contents/{cid}"))["history"]
    assert [h["to"] for h in history][-1] == "published"
    assert client.post(f"{M}/contents/{cid}/status", json={"to": "failed"}).status_code == 409
    cal = data(
        client.get(f"{M}/projects/{pid}/calendar", params={"start": "2026-12-01", "days": 31})
    )
    assert [c["id"] for c in cal["items"]] == [cid]
    assert cal["suggested_free_slots"]


def test_research_requires_sources_for_facts(client: TestClient) -> None:
    pid = _project(client)
    no_source = client.post(
        f"{M}/projects/{pid}/claims", json={"text": "Un dato sin fuente", "kind": "fact"}
    )
    assert no_source.status_code == 422
    source = data(
        client.post(
            f"{M}/projects/{pid}/sources",
            json={"title": "Doc oficial", "url": "https://example.com", "reliability": "alta"},
        )
    )
    fact = data(
        client.post(
            f"{M}/projects/{pid}/claims",
            json={"text": "Un hecho", "kind": "fact", "source_id": source["id"], "topic": "ia"},
        )
    )
    assert fact["verification"] == "pendiente"
    assert (
        data(client.post(f"{M}/claims/{fact['id']}/verify", json={"verification": "verificado"}))[
            "verification"
        ]
        == "verificado"
    )
    report = data(client.get(f"{M}/projects/{pid}/research", params={"topic": "ia"}))
    assert report["facts"][0]["source"]["title"] == "Doc oficial"
    assert "web_search" in report["not_available"]
    empty = data(
        client.post(
            f"{API}/core/instructions", json={"instruction": "Escribe un guion para YouTube"}
        )
    )
    assert [s["tool"] for s in empty["plan"]] == ["media.request"]


def test_uploads_are_validated_and_immutable(client: TestClient, tmp_path: Path) -> None:
    pid = _project(client)
    for name, raw in (
        ("virus.mp4", b"MZ\x90\x00" + b"\0" * 64),
        ("x.svg", b"<svg onload=alert(1)>"),
    ):
        assert (
            client.post(
                f"{M}/projects/{pid}/assets", params={"filename": name}, content=raw
            ).status_code
            == 422
        )
    outside = client.post(f"{M}/projects/{pid}/assets/import-file", json={"path": "/etc/passwd"})
    assert outside.status_code == 403
    text = _upload(client, pid, "notas.md", b"# Notas\nIdeas")
    assert text["kind"] == "text"
    assert (
        client.post(
            f"{M}/projects/{pid}/assets", params={"filename": "copia.md"}, content=b"# Notas\nIdeas"
        ).status_code
        == 409
    )
    assert client.get(f"{M}/assets/{text['id']}/file").content == b"# Notas\nIdeas"
    wrong = client.post(f"{M}/assets/{text['id']}/hide", json={"confirm": "si"})
    assert wrong.status_code == 409
    hidden = data(
        client.post(f"{M}/assets/{text['id']}/hide", json={"confirm": "OCULTAR notas.md"})
    )
    assert hidden["deleted"] is True
    assert data(client.get(f"{M}/projects/{pid}/assets")) == []
    assert client.get(f"{M}/assets/{text['id']}/file").status_code == 200  # el archivo se conserva


@needs_ffmpeg
def test_full_production_flow_with_real_ffmpeg(client: TestClient, tmp_path: Path) -> None:
    pid = _project(client)
    cid = _content(client, pid)
    video = _upload(
        client,
        pid,
        "clip.mp4",
        _media(
            tmp_path,
            "c.mp4",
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
            ],
        ),
    )
    assert video["meta"]["duration_s"] == pytest.approx(6, abs=0.1)
    music = _upload(
        client,
        pid,
        "music.mp3",
        _media(tmp_path, "m.mp3", ["-f", "lavfi", "-i", "anoisesrc=d=8:a=0.05"]),
    )
    cut = data(
        client.post(
            f"{M}/assets/{video['id']}/process",
            json={"operation": "cut", "params": {"start": 1, "end": 3}},
        )
    )
    assert cut["parent_id"] == video["id"]
    assert cut["meta"]["duration_s"] == pytest.approx(2, abs=0.1)
    lineage = data(client.get(f"{M}/assets/{cut['id']}/lineage"))
    assert lineage["ancestors"][0]["id"] == video["id"]
    bad_op = client.post(
        f"{M}/assets/{video['id']}/process", json={"operation": "rm -rf", "params": {}}
    )
    assert bad_op.status_code == 422
    script = data(
        client.post(
            f"{M}/contents/{cid}/scripts",
            json={
                "format": "short",
                "title": "Install Ollama",
                "language": "en",
                "target_seconds": 20,
                "points": [
                    {
                        "heading": "Download",
                        "text": "Download the installer from the official website and run it.",
                    }
                ],
                "cta": "Follow for more",
            },
        )
    )
    assert script["version"] == 1
    edited = data(
        client.put(f"{M}/scripts/{script['id']}", json={"sections": script["sections"][:2]})
    )
    assert (edited["version"], edited["origin"]) == (2, "manual")
    subs = data(
        client.post(
            f"{M}/contents/{cid}/subtitles",
            json={"language": "en", "text": "1\n00:00:00,500 --> 00:00:02,000\nHello\n"},
        )
    )
    assert subs["origin"] == "importado"
    overlap = client.put(
        f"{M}/subtitles/{subs['id']}",
        json={"cues": [{"start": 0, "end": 2, "text": "a"}, {"start": 1, "end": 3, "text": "b"}]},
    )
    assert overlap.status_code == 422
    exported = data(client.post(f"{M}/subtitles/{subs['id']}/export", json={"format": "vtt"}))
    assert client.get(f"{M}/assets/{exported['id']}/file").text.startswith("WEBVTT")
    timeline = {
        "width": 640,
        "height": 360,
        "video": [{"asset_id": video["id"]}],
        "audio": [{"asset_id": music["id"], "role": "music", "volume": 0.2}],
        "subtitles": {"subtitle_id": subs["id"], "burn": True},
    }
    unlicensed = client.post(f"{M}/contents/{cid}/timelines", json={"timeline": timeline})
    assert data(unlicensed)["plan"]["problems"]  # se guarda, pero no se puede renderizar
    assert client.post(f"{M}/timelines/{data(unlicensed)['id']}/render", json={}).status_code == 422
    client.put(
        f"{M}/assets/{music['id']}", json={"rights": {"license": "cc0", "rights_holder": "Autor"}}
    )
    saved = data(client.post(f"{M}/contents/{cid}/timelines", json={"timeline": timeline}))
    assert saved["version"] == 2
    render = data(client.post(f"{M}/timelines/{saved['id']}/render", json={"preview": False}))
    assert render["meta"]["duration_s"] == pytest.approx(6, abs=0.1)
    assert render["origin"] == "derived"
    thumbs = data(
        client.post(
            f"{M}/contents/{cid}/thumbnails",
            json={
                "text": "OLLAMA",
                "variants": [{}, {"text_color": "#FFFF00", "background": "#FFFFFF"}],
            },
        )
    )
    assert [t["legibility"]["rating"] for t in thumbs] == ["AAA", "insuficiente"]
    assert thumbs[0]["operation"]["method"].startswith("composición")
    post = data(
        client.post(
            f"{M}/contents/{cid}/posts",
            json={
                "platform": "youtube",
                "title": "Install Ollama",
                "text": "Steps",
                "asset_ids": [render["id"], thumbs[0]["id"]],
            },
        )
    )
    assert post["status"] == "prepared"
    assert post["publishing"]["api_publishing"] is False
    refused = client.post(f"{M}/posts/{post['id']}/publish")
    assert refused.status_code == 409
    assert "no disponible" in refused.text
    jobs = data(client.get(f"{M}/projects/{pid}/jobs"))
    assert {j["status"] for j in jobs} == {"done"}  # el render sin licencia ni llegó a ffmpeg
    assert all(j["computer_task_id"] for j in jobs if j["status"] == "done")
    seo = data(
        client.post(
            f"{M}/contents/{cid}/seo",
            json={"tags": ["ollama"], "thumbnail_asset_id": thumbs[1]["id"]},
        )
    )
    assert any(c["check"] == "contraste del texto" and c["status"] == "fail" for c in seo["checks"])


@needs_ffmpeg
@pytest.mark.skipif(
    not toolbox().has("local_tts"), reason="el ffmpeg instalado no incluye libflite"
)
def test_narration_and_synced_subtitles(client: TestClient) -> None:
    pid = _project(client)
    cid = _content(client, pid)
    body = {
        "format": "narration",
        "title": "Local AI",
        "language": "en",
        "target_seconds": 20,
        "hook": "none",
        "points": [
            {"heading": "One", "text": "Local models run on your own computer."},
            {"heading": "Two", "text": "They keep your data private and work offline."},
        ],
    }
    script = data(client.post(f"{M}/contents/{cid}/scripts", json=body))
    narration = data(
        client.post(f"{M}/scripts/{script['id']}/narrate", json={"voice": "slt", "pause_s": 0.8})
    )
    assert narration["origin"] == "local_tts"
    assert narration["calibrated_wpm"] > 60
    synced = data(
        client.post(
            f"{M}/contents/{cid}/subtitles/from-narration",
            json={"narration_asset_id": narration["id"], "script_id": script["id"]},
        )
    )
    assert synced["silences_found"] >= 1
    assert synced["cues"][-1]["end"] == pytest.approx(narration["meta"]["duration_s"], abs=0.05)
    es = data(client.post(f"{M}/contents/{cid}/scripts", json=body | {"language": "es"}))
    refused = client.post(f"{M}/scripts/{es['id']}/narrate", json={"voice": "slt"})
    assert refused.status_code == 409  # la voz local solo habla inglés: no se finge
    assert "inglés" in refused.text


def test_analytics_and_monetization_use_only_provided_data(client: TestClient) -> None:
    pid = _project(client)
    assert data(client.get(f"{M}/projects/{pid}/analytics"))["contents"] == 0
    csv = (
        b"Content,Video title,Views,Impressions,Impressions click-through rate (%)\n"
        b"a,A,100,1000,5\nb,B,10,1000,1\nc,C,50,1000,4\n"
    )
    imported = data(
        client.post(f"{M}/projects/{pid}/metrics", params={"file_name": "export.csv"}, content=csv)
    )
    assert imported["rows"] == 3
    again = data(
        client.post(f"{M}/projects/{pid}/metrics", params={"file_name": "export.csv"}, content=csv)
    )
    assert again["rows"] == 3  # reimportar sustituye, no duplica
    assert data(client.get(f"{M}/projects/{pid}/analytics"))["totals"]["views"] == 160
    entry = data(
        client.post(
            f"{M}/projects/{pid}/ledger",
            json={
                "date": "2026-11-01",
                "kind": "income",
                "category": "afiliados",
                "amount": 20,
                "currency": "EUR",
            },
        )
    )
    money = data(client.get(f"{M}/projects/{pid}/monetization", params={"subscribers": 700}))
    assert money["summary"]["by_currency"]["EUR"]["net"] == 20
    assert money["youtube_requirements"]["tiers"][0]["requirements"][0]["status"] == "cumplido"
    assert client.delete(f"{M}/ledger/{entry['id']}").status_code == 200


def test_permissions_by_role_and_human_only_actions(client: TestClient) -> None:
    pid = _project(client)
    viewer = _user(client, "vera", "viewer")
    member = _user(client, "mario", "member")
    assert client.get(f"{M}/projects", headers=viewer).status_code == 200
    assert client.post(f"{M}/projects", json={"name": "Otro"}, headers=viewer).status_code == 403
    assert (
        client.post(
            f"{M}/projects/{pid}/audience", json={"comments": "¿Hola qué tal?"}, headers=viewer
        ).status_code
        == 200
    )
    assert (
        client.post(f"{M}/assets/x/process", json={"operation": "cut"}, headers=viewer).status_code
        == 403
    )
    assert (
        client.post(f"{M}/assets/x/hide", json={"confirm": "x"}, headers=member).status_code == 403
    )
    assert (
        client.post(
            f"{M}/projects/{pid}/contents",
            json={"title": "Pieza", "platform": "youtube", "format": "short"},
            headers=member,
        ).status_code
        == 201
    )


def test_ai_actors_cannot_declare_rights_or_publish(client: TestClient) -> None:
    engine = client.app.state.stanley.modules.get("media")  # type: ignore[attr-defined]
    pid = _project(client)
    cid = engine.planner.add_content(
        pid, ContentIn(title="Pieza", platform="youtube", format="short"), actor="user"
    )["id"]
    for actor in ("core:media", "agent:editor", "service:bot", "ai"):
        with pytest.raises(MediaError, match="Solo una persona"):
            engine.transition(
                cid, "published", actor=actor, evidence={"kind": "manual", "url": "https://x.y"}
            )
        with pytest.raises(MediaError, match="Solo una persona"):
            engine.update_asset("x", actor=actor, rights={"license": "cc0"})
        with pytest.raises(MediaError, match="Solo una persona"):
            engine.upload(pid, "a.md", b"# a", actor=actor, rights={"license": "propia"})


@needs_ffmpeg
def test_brand_repurpose_carousel_languages_and_audience(
    client: TestClient, tmp_path: Path
) -> None:
    pid = _project(client)
    brand = data(
        client.post(
            f"{M}/brands",
            params={"project_id": pid},
            json={
                "name": "Canal",
                "palette": ["#101828", "#FFFFFF"],
                "fonts": ["Fuente Que No Existe"],
                "voice": {"cta": "Suscríbete", "avoid": ["barato"]},
            },
        )
    )
    assert brand["contrast"][0]["rating"] == "AAA"
    assert brand["fonts_installed"] == {"Fuente Que No Existe": False}
    assert data(client.get(f"{M}/projects/{pid}"))["brand"]["id"] == brand["id"]
    cid = _content(client, pid)
    script = data(
        client.post(
            f"{M}/contents/{cid}/scripts",
            json={
                "format": "youtube",
                "title": "Ollama",
                "language": "en",
                "target_seconds": 30,
                "points": [
                    {"heading": "Install", "text": "Install it. It is not barato but free."},
                    {"heading": "Run", "text": "Run a small model first and then a bigger one."},
                ],
            },
        )
    )
    assert script["sections"][-1]["text"] == "Suscríbete"  # CTA de la voz de marca
    assert any("evita" in w for w in script["meta"]["warnings"])
    assert "context_used" in script
    markdown = client.get(f"{M}/scripts/{script['id']}/markdown").text
    assert markdown.startswith("# Ollama")
    video = _upload(
        client,
        pid,
        "long.mp4",
        _media(
            tmp_path,
            "l.mp4",
            [
                "-f",
                "lavfi",
                "-i",
                "testsrc=d=12:s=640x360:r=25",
                "-f",
                "lavfi",
                "-i",
                "sine=d=12",
                "-shortest",
                "-pix_fmt",
                "yuv420p",
            ],
        ),
    )
    subs = data(
        client.post(
            f"{M}/contents/{cid}/subtitles",
            json={
                "language": "en",
                "text": "1\n00:00:01,000 --> 00:00:03,000\nHi\n\n"
                "2\n00:00:08,000 --> 00:00:09,000\nBye\n",
            },
        )
    )
    assert subs["readability"]["too_fast"] == []
    result = data(
        client.post(
            f"{M}/contents/{cid}/repurpose",
            json={
                "video_asset_id": video["id"],
                "targets": ["youtube_shorts", "tiktok"],
                "segments": [{"start": 0, "end": 6, "title": "Install in 6 seconds"}],
                "hashtags": ["ollama"],
                "cta": "Follow",
            },
        )
    )
    assert [c["platform"] for c in result["created"]] == ["youtube_shorts", "tiktok"]
    assert result["subtitles_used"] is True
    child = data(client.get(f"{M}/contents/{result['created'][0]['content_id']}"))
    assert child["parent_id"] == cid
    clip = next(a for a in child["assets"] if a["kind"] == "video")
    assert (clip["meta"]["width"], clip["meta"]["height"]) == (1080, 1920)
    assert clip["meta"]["duration_s"] == pytest.approx(6, abs=0.1)
    assert child["subtitles"][0]["origin"] == "del contenido original"
    too_many = client.post(
        f"{M}/contents/{cid}/repurpose",
        json={
            "video_asset_id": video["id"],
            "targets": ["tiktok"],
            "segments": [{"start": 0, "end": 2}] * 7,
        },
    )
    assert too_many.status_code == 422
    slides = data(client.post(f"{M}/contents/{cid}/carousel"))
    assert len(slides) == 4  # portada + 2 ideas + cierre
    assert {(s["meta"]["width"], s["meta"]["height"]) for s in slides} == {(1080, 1350)}
    version = data(
        client.post(
            f"{M}/contents/{cid}/languages", json={"language": "es", "title": "Ollama en español"}
        )
    )
    assert version["content"]["language"] == "es"
    assert version["translation"]["automatic"] is False
    client.put(f"{M}/projects/{pid}/glossary", json={"glossary": [{"term": "Ollama"}]})
    check = data(
        client.post(
            f"{M}/projects/{pid}/translation/check",
            json={
                "source": "Install Ollama",
                "translated": "Instala el programa",
                "cues": subs["cues"],
            },
        )
    )
    assert check["glossary_problems"][0]["term"] == "Ollama"
    audience = data(
        client.post(
            f"{M}/projects/{pid}/audience",
            json={
                "comments": "¿Funciona sin GPU?\n¿funciona sin gpu?",
                "competitors_csv": "title,channel,views\nGPU guide,x,900\nGPU tips,y,100\n",
            },
        )
    )
    assert audience["questions"]["top_questions"][0]["times"] == 2
    assert audience["competitors"]["videos"] == 2
    wave = data(
        client.post(
            f"{M}/assets/{video['id']}/process", json={"operation": "extract_audio", "params": {}}
        )
    )
    norm = data(
        client.post(
            f"{M}/assets/{wave['id']}/process",
            json={"operation": "normalize", "params": {"lufs": -14}},
        )
    )
    assert norm["operation"]["params"] == {"lufs": -14}
    assert (
        client.post(
            f"{M}/assets/{wave['id']}/process", json={"operation": "cut", "params": {}}
        ).status_code
        == 422
    )
    assert data(client.post(f"{M}/assets/{video['id']}/silences")) == []
