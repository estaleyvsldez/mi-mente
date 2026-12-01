"""Interfaz web mínima servida por el backend.

Secciones: **Memoria** (``/memoria``, Bloque 9), **Misiones y agentes** (``/misiones``,
Bloque 10) y **Ordenador** (``/ordenador``, Bloque 11). El frontend completo (Bloque 6) no se
ha construido y aquí no se reconstruye: las páginas son estáticas y obtienen todos los datos de
la API.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response

UI_DIR = Path(__file__).resolve().parent.parent / "ui"
ASSETS = {
    "memoria.js": "text/javascript",
    "memoria.css": "text/css",
    "misiones.js": "text/javascript",
    "misiones.css": "text/css",
    "ordenador.js": "text/javascript",
    "ordenador.css": "text/css",
}


def install_ui(app: FastAPI) -> None:
    @app.get("/memoria", include_in_schema=False)
    def memory_page() -> HTMLResponse:
        return HTMLResponse((UI_DIR / "memoria.html").read_text(encoding="utf-8"))

    @app.get("/misiones", include_in_schema=False)
    def missions_page() -> HTMLResponse:
        return HTMLResponse((UI_DIR / "misiones.html").read_text(encoding="utf-8"))

    @app.get("/ordenador", include_in_schema=False)
    def computer_page() -> HTMLResponse:
        return HTMLResponse((UI_DIR / "ordenador.html").read_text(encoding="utf-8"))

    @app.get("/ui/{name}", include_in_schema=False)
    def asset(name: str) -> Response:
        media = ASSETS.get(name)
        if media is None:  # solo archivos conocidos: sin recorrido de rutas
            raise HTTPException(status_code=404)
        return Response((UI_DIR / name).read_bytes(), media_type=f"{media}; charset=utf-8")
