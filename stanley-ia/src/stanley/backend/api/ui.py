"""Interfaz web mínima servida por el backend.

Secciones: **Memoria** (``/memoria``, Bloque 9), **Misiones y agentes** (``/misiones``,
Bloque 10), **Ordenador** (``/ordenador``, Bloque 11), **Seguridad** (``/seguridad``),
**Acceso** (``/acceso``, Bloque 12), **Desarrollo** (``/desarrollo``, Bloque 13), **Quant**
(``/quant``, Bloque 14) y **Media** (``/media``, Bloque 15). Las páginas
no contienen datos: todo se pide a la API con la sesión (``sesion.js``). El frontend completo
(Bloque 6) no se ha construido y aquí no se reconstruye: las páginas son estáticas y obtienen
todos los datos de la API.
"""

from __future__ import annotations

from collections.abc import Callable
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
    "sesion.js": "text/javascript",
    "acceso.js": "text/javascript",
    "seguridad.js": "text/javascript",
    "seguridad.css": "text/css",
    "desarrollo.js": "text/javascript",
    "desarrollo.css": "text/css",
    "quant.js": "text/javascript",
    "quant.css": "text/css",
    "media.js": "text/javascript",
    "media.css": "text/css",
}
PAGES = {
    "/memoria": "memoria.html",
    "/misiones": "misiones.html",
    "/ordenador": "ordenador.html",
    "/acceso": "acceso.html",
    "/seguridad": "seguridad.html",
    "/desarrollo": "desarrollo.html",
    "/quant": "quant.html",
    "/media": "media.html",
}


def _page(filename: str) -> Callable[[], HTMLResponse]:
    def page() -> HTMLResponse:
        return HTMLResponse((UI_DIR / filename).read_text(encoding="utf-8"))

    return page


def install_ui(app: FastAPI) -> None:
    for route, filename in PAGES.items():
        app.add_api_route(route, _page(filename), include_in_schema=False, methods=["GET"])

    @app.get("/ui/{name}", include_in_schema=False)
    def asset(name: str) -> Response:
        media = ASSETS.get(name)
        if media is None:  # solo archivos conocidos: sin recorrido de rutas
            raise HTTPException(status_code=404)
        return Response((UI_DIR / name).read_bytes(), media_type=f"{media}; charset=utf-8")
