"""Asset Manager: biblioteca central de recursos multimedia de cada proyecto.

- **Originales inmutables:**
  - se guardan una vez, con su SHA-256, en ``originales/`` y en solo lectura;
  - nunca se modifican;
  - **nunca se borran automáticamente**: borrar es una acción humana explícita que solo oculta
    el registro (el archivo se conserva).
- **Derivados:** cada operación (cortar, normalizar, renderizar…) crea un recurso nuevo en
  ``derivados/``, enlazado con su origen (``parent_id``) y con la operación exacta (comando
  incluido). Así se reconstruye el historial y la versión.
- **Validación:**
  - por la firma del contenido (``formats.sniff``), con un tamaño máximo por tipo;
  - además, ffprobe debe poder leer el audio, el vídeo y las imágenes. Si no puede, el archivo
    se rechaza y se elimina.
- **Derechos:** licencia, titular, atribución y, cuando corresponde, consentimiento (imagen o
  voz de una persona).
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select

from stanley.backend.db import Database
from stanley.backend.db.models import MediaAsset, MediaAssetLink, MediaProject
from stanley.media.formats import MB, Format, FormatError, safe_name, safe_stem, sniff
from stanley.media.runner import MediaRunError, MediaRunner

ORIGINALS = "originales"
DERIVED = "derivados"
PROBED_KINDS = ("video", "audio", "image")
LICENSES = (
    "propia",
    "cc0",
    "cc-by",
    "cc-by-sa",
    "licencia-comercial",
    "uso-autorizado",
    "desconocida",
)


class AssetError(ValueError):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def summarize_probe(data: dict[str, Any]) -> dict[str, Any]:
    """Lo esencial de ffprobe: duración, tamaño, fps, códecs y audio."""
    fmt = data.get("format") or {}
    out: dict[str, Any] = {"container": fmt.get("format_name", "")}
    if fmt.get("duration"):
        out["duration_s"] = round(float(fmt["duration"]), 3)
    if fmt.get("bit_rate"):
        out["bit_rate"] = int(fmt["bit_rate"])
    for s in data.get("streams") or []:
        if s.get("codec_type") == "video" and "width" not in out:
            out |= {
                "width": s.get("width"),
                "height": s.get("height"),
                "vcodec": s.get("codec_name"),
            }
            rate = str(s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1")
            num, _, den = rate.partition("/")
            if den and float(den):
                out["fps"] = round(float(num) / float(den), 3)
        if s.get("codec_type") == "audio" and "acodec" not in out:
            out |= {
                "acodec": s.get("codec_name"),
                "sample_rate": int(s.get("sample_rate") or 0),
                "channels": s.get("channels"),
            }
    return out


def asset_dict(a: MediaAsset) -> dict[str, Any]:
    return {
        "id": a.id,
        "project_id": a.project_id,
        "kind": a.kind,
        "name": a.name,
        "path": a.path,
        "sha256": a.sha256,
        "size": a.size,
        "mime": a.mime,
        "meta": a.meta,
        "origin": a.origin,
        "operation": a.operation,
        "parent_id": a.parent_id,
        "version": a.version,
        "license": a.license,
        "rights_holder": a.rights_holder,
        "attribution": a.attribution,
        "consent": a.consent,
        "tags": a.tags,
        "created_by": a.created_by,
        "created_at": a.created_at.isoformat(),
        "deleted": a.deleted_at is not None,
    }


class AssetLibrary:
    def __init__(self, db: Database, root: Path) -> None:
        self.db = db
        self.root = root  # workspace/media

    # --- carpetas ---------------------------------------------------------------------------
    def project_dir(self, project_id: str) -> Path:
        with self.db.transaction() as s:
            project = s.get(MediaProject, project_id)
            if project is None:
                raise AssetError(f"Proyecto multimedia inexistente: {project_id}", "not_found")
            folder = self.root / project.slug
        for sub in (ORIGINALS, DERIVED, "exportaciones"):
            (folder / sub).mkdir(parents=True, exist_ok=True)
        return folder

    # --- alta -------------------------------------------------------------------------------
    def add_upload(
        self,
        project_id: str,
        filename: str,
        data: bytes,
        runner: MediaRunner,
        *,
        actor: str,
        rights: dict[str, Any] | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        try:
            fmt = sniff(data, filename)
        except FormatError as exc:
            raise AssetError(str(exc)) from exc
        return self._store(
            project_id,
            filename,
            fmt,
            sha256(data),
            len(data),
            lambda dest: dest.write_bytes(data),
            runner,
            actor=actor,
            rights=rights,
            tags=tags,
        )

    def add_path(
        self,
        project_id: str,
        source: Path,
        runner: MediaRunner,
        *,
        actor: str,
        rights: dict[str, Any] | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        """Importa un archivo grande del disco **copiándolo por bloques** (sin cargarlo entero)."""
        size = source.stat().st_size
        with source.open("rb") as handle:
            head = handle.read(65536)
        try:
            fmt = sniff(head, source.name)
        except FormatError as exc:
            raise AssetError(str(exc)) from exc
        if size > fmt.max_bytes:
            raise AssetError(f"{fmt.ext[1:].upper()} supera el máximo de {fmt.max_bytes // MB} MB")
        return self._store(
            project_id,
            source.name,
            fmt,
            file_sha256(source),
            size,
            lambda dest: shutil.copyfile(source, dest),
            runner,
            actor=actor,
            rights=rights,
            tags=tags,
        )

    def _store(
        self,
        project_id: str,
        filename: str,
        fmt: Format,
        digest: str,
        size: int,
        write: Callable[[Path], object],
        runner: MediaRunner,
        *,
        actor: str,
        rights: dict[str, Any] | None,
        tags: list[str] | None,
    ) -> dict[str, Any]:
        folder = self.project_dir(project_id)
        with self.db.transaction() as s:
            same = s.scalars(
                select(MediaAsset).where(
                    MediaAsset.project_id == project_id,
                    MediaAsset.sha256 == digest,
                    MediaAsset.deleted_at.is_(None),
                )
            ).first()
            if same is not None:
                raise AssetError(f"Ese archivo ya está en la biblioteca ({same.name})", "conflict")
        rel = f"{ORIGINALS}/{uuid.uuid4().hex[:8]}-{safe_name(filename, fmt)}"
        path = folder / rel
        write(path)
        try:
            meta = self._probe(fmt.kind, rel, folder, runner)
        except AssetError:
            path.unlink(missing_ok=True)
            raise
        _read_only(path)
        return self._insert(
            project_id,
            kind=fmt.kind,
            name=filename[:300] or path.name,
            rel=rel,
            digest=digest,
            size=size,
            mime=fmt.mime,
            meta=meta,
            origin="upload",
            operation={},
            parent_id=None,
            actor=actor,
            rights=rights or {},
            tags=tags or [],
        )

    def register_output(
        self,
        project_id: str,
        rel: str,
        runner: MediaRunner,
        *,
        actor: str,
        operation: dict[str, Any],
        parent_id: str | None,
        origin: str = "derived",
        name: str = "",
        tags: list[str] | None = None,
        rights: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Registra un archivo producido por STANLEY (derivado o de un proveedor)."""
        folder = self.project_dir(project_id)
        path = folder / rel
        if not path.is_file():
            raise AssetError(f"La operación no produjo el archivo esperado: {rel}", "failed")
        with path.open("rb") as handle:
            head = handle.read(65536)
        try:
            fmt = sniff(head, rel)
        except FormatError as exc:
            raise AssetError(f"Salida no válida: {exc}") from exc
        meta = self._probe(fmt.kind, rel, folder, runner)
        parent_version = 0
        inherited: dict[str, Any] = {}
        if parent_id:
            parent = self.get(parent_id)
            parent_version = parent["version"]
            inherited = {
                "license": parent["license"],
                "rights_holder": parent["rights_holder"],
                "attribution": parent["attribution"],
                "consent": parent["consent"],
            }
        _read_only(path)
        return self._insert(
            project_id,
            kind=fmt.kind,
            name=name or Path(rel).name,
            rel=rel,
            digest=file_sha256(path),
            size=path.stat().st_size,
            mime=fmt.mime,
            meta=meta,
            origin=origin,
            operation=operation,
            parent_id=parent_id,
            actor=actor,
            rights=rights or inherited,
            tags=tags or [],
            version=parent_version + 1,
        )

    def new_output_path(self, project_id: str, stem: str, ext: str) -> str:
        """Ruta relativa nueva (nunca existente) para el resultado de una operación."""
        self.project_dir(project_id)
        stamp = f"{datetime.now(UTC):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
        return f"{DERIVED}/{stamp}-{safe_stem(stem)}{ext}"

    def _probe(self, kind: str, rel: str, folder: Path, runner: MediaRunner) -> dict[str, Any]:
        if kind not in PROBED_KINDS:
            return {}
        try:
            return summarize_probe(runner.probe(rel, folder))
        except MediaRunError as exc:
            raise AssetError(
                f"El archivo no se puede decodificar (posible archivo dañado o malicioso): {exc}"
            ) from exc

    def _insert(
        self,
        project_id: str,
        *,
        kind: str,
        name: str,
        rel: str,
        digest: str,
        size: int,
        mime: str,
        meta: dict[str, Any],
        origin: str,
        operation: dict[str, Any],
        parent_id: str | None,
        actor: str,
        rights: dict[str, Any],
        tags: list[str],
        version: int = 1,
    ) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = MediaAsset(
                project_id=project_id,
                kind=kind,
                name=name,
                path=rel,
                sha256=digest,
                size=size,
                mime=mime,
                meta=meta,
                origin=origin,
                operation=operation,
                parent_id=parent_id,
                version=version,
                license=str(rights.get("license") or "desconocida"),
                rights_holder=str(rights.get("rights_holder") or ""),
                attribution=str(rights.get("attribution") or ""),
                consent=dict(rights.get("consent") or {}),
                tags=sorted({t.strip().lower() for t in tags if t.strip()}),
                created_by=actor,
            )
            s.add(row)
            s.flush()
            return asset_dict(row)

    # --- consulta ---------------------------------------------------------------------------
    def get(self, asset_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = s.get(MediaAsset, asset_id)
            if row is None:
                raise AssetError(f"Recurso inexistente: {asset_id}", "not_found")
            return asset_dict(row)

    def path_of(self, asset_id: str) -> tuple[dict[str, Any], Path]:
        asset = self.get(asset_id)
        folder = self.project_dir(asset["project_id"])
        path = (folder / asset["path"]).resolve()
        if not path.is_relative_to(folder.resolve()) or not path.is_file():
            raise AssetError("El archivo del recurso no está disponible", "not_found")
        return asset, path

    def search(
        self,
        project_id: str,
        *,
        kind: str | None = None,
        tag: str | None = None,
        text: str | None = None,
        include_deleted: bool = False,
    ) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            query = select(MediaAsset).where(MediaAsset.project_id == project_id)
            if not include_deleted:
                query = query.where(MediaAsset.deleted_at.is_(None))
            if kind:
                query = query.where(MediaAsset.kind == kind)
            if text:
                like = f"%{text.lower()}%"
                query = query.where(
                    or_(MediaAsset.name.ilike(like), MediaAsset.attribution.ilike(like))
                )
            rows = [asset_dict(r) for r in s.scalars(query.order_by(MediaAsset.created_at.desc()))]
        if tag:
            rows = [r for r in rows if tag.lower() in r["tags"]]
        return rows

    def lineage(self, asset_id: str) -> dict[str, Any]:
        """Historial: cadena de orígenes hasta el original y derivados directos."""
        chain = [self.get(asset_id)]
        while chain[-1]["parent_id"] and len(chain) < 50:
            chain.append(self.get(chain[-1]["parent_id"]))
        with self.db.transaction() as s:
            children = [
                asset_dict(r)
                for r in s.scalars(select(MediaAsset).where(MediaAsset.parent_id == asset_id))
            ]
        return {"asset": chain[0], "ancestors": chain[1:], "derived": children}

    # --- cambios ----------------------------------------------------------------------------
    def update(
        self,
        asset_id: str,
        *,
        tags: list[str] | None = None,
        rights: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = s.get(MediaAsset, asset_id)
            if row is None:
                raise AssetError(f"Recurso inexistente: {asset_id}", "not_found")
            if tags is not None:
                row.tags = sorted({t.strip().lower() for t in tags if t.strip()})
            if rights is not None:
                if "license" in rights and rights["license"] not in LICENSES:
                    raise AssetError(f"Licencia no reconocida. Opciones: {', '.join(LICENSES)}")
                for key in ("license", "rights_holder", "attribution"):
                    if key in rights:
                        setattr(row, key, str(rights[key] or ""))
                if "consent" in rights:
                    row.consent = dict(rights["consent"] or {})
            return asset_dict(row)

    def hide(self, asset_id: str) -> dict[str, Any]:
        """Oculta el recurso de la biblioteca. El archivo **no** se borra del disco."""
        with self.db.transaction() as s:
            row = s.get(MediaAsset, asset_id)
            if row is None:
                raise AssetError(f"Recurso inexistente: {asset_id}", "not_found")
            row.deleted_at = datetime.now(UTC)
            return asset_dict(row)

    def link(self, asset_id: str, content_id: str, role: str) -> None:
        with self.db.transaction() as s:
            exists = s.scalars(
                select(MediaAssetLink).where(
                    MediaAssetLink.asset_id == asset_id,
                    MediaAssetLink.content_id == content_id,
                    MediaAssetLink.role == role,
                )
            ).first()
            if exists is None:
                s.add(MediaAssetLink(asset_id=asset_id, content_id=content_id, role=role))

    def linked(self, content_id: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.execute(
                select(MediaAsset, MediaAssetLink.role)
                .join(MediaAssetLink, MediaAssetLink.asset_id == MediaAsset.id)
                .where(MediaAssetLink.content_id == content_id, MediaAsset.deleted_at.is_(None))
            ).all()
            return [asset_dict(a) | {"role": role} for a, role in rows]


def _read_only(path: Path) -> None:
    """Protege el archivo contra escrituras accidentales (también en Windows)."""
    mode = path.stat().st_mode
    os.chmod(path, mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
