"""Monetization: ingresos y gastos registrados, rendimiento económico y requisitos.

- Los importes los introduce la persona (o una integración autorizada, hoy ninguna). **No se
  inventan cifras ni se garantizan ingresos.**
- Cada divisa se suma por separado: STANLEY no convierte divisas sin un tipo de cambio con su
  fuente.
- Los requisitos de monetización de las plataformas cambian. Los que se muestran proceden de su
  documentación pública según el conocimiento de STANLEY, **no se han verificado en línea en
  esta sesión** y cada uno indica su fuente. El progreso solo se calcula con datos importados.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

INCOME = (
    "publicidad",
    "patrocinio",
    "afiliados",
    "productos_digitales",
    "membresias",
    "donaciones",
    "servicios",
    "otros_ingresos",
)
EXPENSES = (
    "equipo",
    "software",
    "musica_licencias",
    "freelance",
    "publicidad_pagada",
    "formacion",
    "otros_gastos",
)
SOURCES = {
    "publicidad": "Ingresos por anuncios del programa de la plataforma: se registran desde sus "
    "informes de ingresos",
    "patrocinio": "Acuerdos con marcas: importe, fechas y obligaciones de cada acuerdo",
    "afiliados": "Comisiones por enlaces: clics y ventas del panel de cada programa",
    "productos_digitales": "Cursos, plantillas, libros: ventas y costes de la plataforma de venta",
    "membresias": "Suscripciones de pago de la audiencia: altas, bajas e ingresos",
    "donaciones": "Aportaciones voluntarias (Super Thanks, Ko-fi…)",
}
YOUTUBE_REQUIREMENTS: dict[str, Any] = {
    "source": "Programa de Partners de YouTube (support.google.com/youtube/answer/72851)",
    "verification": "Según la documentación pública conocida; no verificado en línea en esta "
    "sesión. Compruébalo antes de decidir",
    "tiers": [
        {
            "name": "Acceso inicial (funciones de apoyo de los fans)",
            "subscribers": 500,
            "public_uploads_90d": 3,
            "alternatives": [{"watch_hours_365d": 3000}, {"shorts_views_90d": 3_000_000}],
        },
        {
            "name": "Ingresos por publicidad",
            "subscribers": 1000,
            "alternatives": [{"watch_hours_365d": 4000}, {"shorts_views_90d": 10_000_000}],
        },
    ],
}


class LedgerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    kind: Literal["income", "expense"]
    category: str
    amount: float = Field(gt=0, le=1e9)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    source: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=2000)
    content_id: str | None = Field(default=None, max_length=36)

    @field_validator("category")
    @classmethod
    def _category(cls, value: str) -> str:
        if value not in INCOME + EXPENSES:
            raise ValueError(f"Categoría desconocida. Ingresos: {INCOME}; gastos: {EXPENSES}")
        return value


def summarize(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Totales por divisa, mes, categoría y contenido (sin convertir divisas)."""
    by_currency: dict[str, dict[str, float]] = defaultdict(lambda: {"income": 0.0, "expense": 0.0})
    by_month: dict[str, dict[str, dict[str, float]]] = defaultdict(
        lambda: defaultdict(lambda: {"income": 0.0, "expense": 0.0})
    )
    by_category: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    by_content: dict[str, dict[str, dict[str, float]]] = defaultdict(
        lambda: defaultdict(lambda: {"income": 0.0, "expense": 0.0})
    )
    for e in entries:
        cur, kind, amount = e["currency"], e["kind"], float(e["amount"])
        by_currency[cur][kind] += amount
        by_month[e["date"][:7]][cur][kind] += amount
        by_category[e["category"]][cur] += amount
        if e.get("content_id"):
            by_content[e["content_id"]][cur][kind] += amount
    return {
        "by_currency": {
            c: v | {"net": round(v["income"] - v["expense"], 2)} for c, v in by_currency.items()
        },
        "by_month": {m: dict(v) for m, v in sorted(by_month.items())},
        "by_category": {k: dict(v) for k, v in by_category.items()},
        "by_content": {
            k: {c: v | {"net": round(v["income"] - v["expense"], 2)} for c, v in cur.items()}
            for k, cur in by_content.items()
        },
        "entries": len(entries),
        "note": "Importes registrados por la persona; cada divisa por separado",
    }


def youtube_progress(values: dict[str, float | None]) -> dict[str, Any]:
    """Progreso hacia cada nivel con los valores conocidos (los que faltan se marcan)."""
    tiers = []
    for tier in YOUTUBE_REQUIREMENTS["tiers"]:
        checks = []
        for key in ("subscribers", "public_uploads_90d"):
            if key in tier:
                checks.append(_progress(key, tier[key], values.get(key)))
        alternatives = [
            _progress(k, target, values.get(k))
            for alt in tier["alternatives"]
            for k, target in alt.items()
        ]
        tiers.append({"name": tier["name"], "requirements": checks, "one_of": alternatives})
    return {
        "tiers": tiers,
        "source": YOUTUBE_REQUIREMENTS["source"],
        "verification": YOUTUBE_REQUIREMENTS["verification"],
    }


def _progress(key: str, target: float, value: float | None) -> dict[str, Any]:
    if value is None:
        return {"metric": key, "target": target, "value": None, "status": "sin datos"}
    return {
        "metric": key,
        "target": target,
        "value": value,
        "pct": round(min(100.0, 100 * value / target), 1),
        "status": "cumplido" if value >= target else "pendiente",
    }


def currency_ok(text: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{3}", text))
