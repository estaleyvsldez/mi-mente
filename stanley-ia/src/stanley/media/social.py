"""Social Media Engine: paquetes de publicación, comprobaciones y estado de cada integración.

**Preparar** una publicación es real:
- texto, hashtags, archivos y comprobaciones contra los límites de la plataforma
  (proporción, duración, longitud del texto, miniatura, licencias);
- una carpeta de exportación con los archivos, el texto y un ``metadata.json``, lista para
  subirla a mano.

**Publicar por API** exige el adaptador de la plataforma, sus credenciales (OAuth) y sus
permisos, y hoy **ninguno está implementado**. STANLEY no simula una publicación correcta. Una
pieza solo se marca «publicada» en dos casos:
- con la respuesta real de la API;
- con la URL de la publicación que hizo la persona por su cuenta.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from stanley.media.formats import safe_stem
from stanley.media.platforms import PLATFORM_SPECS, aspect_ratio, spec
from stanley.media.providers import IMPLEMENTED

_HASHTAG = re.compile(r"^#?[\wáéíóúñü]{1,100}$", re.IGNORECASE)


class SocialError(ValueError):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind


def normalize_hashtags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for tag in tags:
        tag = tag.strip()
        if not tag:
            continue
        if not _HASHTAG.match(tag):
            raise SocialError(f"Hashtag no válido: {tag}")
        tag = tag if tag.startswith("#") else f"#{tag}"
        if tag.lower() not in {t.lower() for t in out}:
            out.append(tag)
    return out


def check_package(
    platform: str,
    *,
    title: str,
    text: str,
    hashtags: list[str],
    video: dict[str, Any] | None,
    thumbnail: dict[str, Any] | None,
    assets: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Comprobaciones antes de publicar: ``ok``, ``warn`` o ``fail``, con su base."""
    s = spec(platform)
    if platform not in PLATFORM_SPECS:
        raise SocialError(f"Plataforma sin especificación: {platform}")
    checks = []

    def add(name: str, ok: bool, detail: str, basis: str = "regla de la plataforma") -> None:
        checks.append(
            {"check": name, "status": "ok" if ok else "fail", "detail": detail, "basis": basis}
        )

    if s.get("title_max"):
        add("título", 0 < len(title) <= s["title_max"], f"{len(title)}/{s['title_max']}")
    limit = s.get("caption_max") or s.get("description_max")
    full = text + (" " + " ".join(hashtags) if hashtags else "")
    if limit:
        add("texto", len(full) <= limit, f"{len(full)}/{limit} caracteres con hashtags")
    if s.get("hashtags_max"):
        add("hashtags", len(hashtags) <= s["hashtags_max"], f"{len(hashtags)}/{s['hashtags_max']}")
    if video:
        _video_checks(s, video, add)
    elif platform in ("youtube", "youtube_shorts", "tiktok", "instagram_reels"):
        add("vídeo", False, "Esta plataforma necesita un vídeo")
    if platform == "youtube":
        checks.append(_thumbnail_check(s, thumbnail))
    unlicensed = [a["name"] for a in assets if a["license"] in ("", "desconocida")]
    if unlicensed:
        checks.append(
            {
                "check": "derechos",
                "status": "warn",
                "basis": "derechos de autor",
                "detail": f"Recursos sin licencia declarada: {unlicensed}",
            }
        )
    return checks


def _thumbnail_check(s: dict[str, Any], thumbnail: dict[str, Any] | None) -> dict[str, str]:
    if not thumbnail:
        return {
            "check": "miniatura",
            "status": "warn",
            "detail": "Sin miniatura propia",
            "basis": "heurística",
        }
    meta, rules = thumbnail["meta"], s["thumbnail"]
    ok = (meta.get("width") or 0) >= rules["min_width"] and thumbnail["size"] <= rules["max_bytes"]
    return {
        "check": "miniatura",
        "status": "ok" if ok else "fail",
        "detail": f"{meta.get('width')}×{meta.get('height')}, {thumbnail['size'] / 1e6:.2f} MB",
        "basis": "regla de la plataforma",
    }


def _video_checks(s: dict[str, Any], video: dict[str, Any], add: Any) -> None:
    meta = video["meta"]
    w, h = meta.get("width") or 0, meta.get("height") or 0
    if w and h and s.get("aspect"):
        want = aspect_ratio(s["aspect"])
        add("proporción", abs(w / h - want) < 0.02, f"{w}×{h}; se espera {s['aspect']}")
    limit = s.get("max_seconds")
    if limit:
        d = float(meta.get("duration_s") or 0)
        add("duración", d <= limit, f"{d:.1f} s (máximo {limit} s)")


def export_package(
    project_dir: Path,
    content: dict[str, Any],
    platform: str,
    *,
    title: str,
    text: str,
    hashtags: list[str],
    files: list[tuple[dict[str, Any], Path]],
    checks: list[dict[str, str]],
) -> str:
    """Carpeta ``exportaciones/<plataforma>-<pieza>-<fecha>/`` con archivos, texto y metadatos."""
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    rel = f"exportaciones/{platform}-{safe_stem(content['title'])[:40]}-{stamp}"
    folder = project_dir / rel
    folder.mkdir(parents=True, exist_ok=False)
    for asset, path in files:
        shutil.copy2(path, folder / Path(asset["path"]).name)
    (folder / "texto.txt").write_text(
        "\n\n".join(x for x in (title, text, " ".join(hashtags)) if x), encoding="utf-8"
    )
    meta = {
        "platform": platform,
        "content_id": content["id"],
        "title": title,
        "text": text,
        "hashtags": hashtags,
        "files": [
            {
                "name": Path(a["path"]).name,
                "sha256": a["sha256"],
                "license": a["license"],
                "rights_holder": a["rights_holder"],
                "attribution": a["attribution"],
            }
            for a, _ in files
        ],
        "checks": checks,
        "status": "preparado: pendiente de publicar",
        "prepared_at": datetime.now(UTC).isoformat(),
    }
    (folder / "metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return rel


def publish_status(platform: str) -> dict[str, Any]:
    implemented = platform in IMPLEMENTED
    return {
        "platform": platform,
        "api_publishing": implemented,
        "note": "Publicación por API disponible"
        if implemented
        else "Publicación por API no disponible: falta el adaptador de la plataforma, sus "
        "credenciales OAuth y sus permisos. Usa la carpeta exportada para publicar a mano y "
        "registra después la URL",
    }
