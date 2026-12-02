"""Brand Identity: nombre, logotipo, paleta, tipografías, estilo, voz, referencias y plantillas.

La coherencia visual se comprueba con medidas, no con opiniones:
- **contraste WCAG 2.x** entre los colores que se usarán juntos (texto sobre fondo);
- **tipografías realmente instaladas** en el equipo: si no lo están, ffmpeg usaría otra
  distinta, y se avisa.
"""

from __future__ import annotations

import re
from itertools import combinations
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from stanley.backend.db import Database
from stanley.backend.db.models import MediaBrand

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class BrandError(ValueError):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind


class BrandVoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tone: str = Field(default="", max_length=200)  # p. ej. "cercano y riguroso"
    person: str = Field(default="tú", max_length=20)  # tú / usted / vosotros
    vocabulary: list[str] = Field(default_factory=list, max_length=50)
    avoid: list[str] = Field(default_factory=list, max_length=50)
    cta: str = Field(default="", max_length=300)


class BrandIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    logo_asset_id: str | None = Field(default=None, max_length=36)
    palette: list[str] = Field(default_factory=list, max_length=12)
    fonts: list[str] = Field(default_factory=list, max_length=6)
    visual_style: str = Field(default="", max_length=4000)
    voice: BrandVoice = Field(default_factory=BrandVoice)
    references: list[str] = Field(default_factory=list, max_length=30)
    templates: dict[str, Any] = Field(default_factory=dict)

    @field_validator("palette")
    @classmethod
    def _palette(cls, value: list[str]) -> list[str]:
        bad = [c for c in value if not HEX.match(c)]
        if bad:
            raise ValueError(f"Colores no válidos (formato #RRGGBB): {bad}")
        return [c.upper() for c in value]


def luminance(hex_color: str) -> float:
    """Luminancia relativa (WCAG 2.x)."""

    def channel(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def rating(ratio: float, large_text: bool = True) -> str:
    """AA: 4,5:1 (texto normal) o 3:1 (texto grande, como el de una miniatura)."""
    if ratio >= 7:
        return "AAA"
    if ratio >= (3 if large_text else 4.5):
        return "AA"
    return "insuficiente"


def palette_report(palette: list[str]) -> list[dict[str, Any]]:
    pairs = [
        {"a": a, "b": b, "ratio": round(contrast(a, b), 2), "rating": rating(contrast(a, b))}
        for a, b in combinations(palette, 2)
    ]
    return sorted(pairs, key=lambda p: -p["ratio"])


def brand_dict(b: MediaBrand, installed_fonts: list[str] | None = None) -> dict[str, Any]:
    installed = {f.lower() for f in installed_fonts or []}
    return {
        "id": b.id,
        "name": b.name,
        "logo_asset_id": b.logo_asset_id,
        "palette": b.palette,
        "fonts": b.fonts,
        "fonts_installed": {f: f.lower() in installed for f in b.fonts},
        "visual_style": b.visual_style,
        "voice": b.voice,
        "references": b.references,
        "templates": b.templates,
        "contrast": palette_report(b.palette),
        "created_at": b.created_at.isoformat(),
    }


class Brands:
    def __init__(self, db: Database) -> None:
        self.db = db

    def save(
        self, data: BrandIn, *, owner: str, brand_id: str | None = None, fonts: list[str]
    ) -> dict[str, Any]:
        with self.db.transaction() as s:
            if brand_id:
                row = s.get(MediaBrand, brand_id)
                if row is None:
                    raise BrandError("Marca inexistente", "not_found")
            else:
                row = MediaBrand(owner=owner, name=data.name)
                s.add(row)
            for key, value in data.model_dump(exclude={"voice"}).items():
                setattr(row, key, value)
            row.voice = data.voice.model_dump()
            s.flush()
            return brand_dict(row, fonts)

    def get(self, brand_id: str, fonts: list[str]) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = s.get(MediaBrand, brand_id)
            if row is None:
                raise BrandError("Marca inexistente", "not_found")
            return brand_dict(row, fonts)

    def list(self, fonts: list[str]) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            return [brand_dict(r, fonts) for r in s.scalars(select(MediaBrand))]
