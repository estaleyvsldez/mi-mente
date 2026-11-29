"""Puente de la versión web: ejecuta la API de MATH LAB dentro del navegador.

El frontend no habla con un servidor: sus peticiones /api/* llegan a este
módulo (a través de un Web Worker con Pyodide) y se despachan directamente a
las mismas funciones de `backend/app/api/routes.py`. Así la versión web usa
exactamente el mismo motor, la misma lógica de enseñanza y las mismas pruebas.

No se usa el servidor ASGI de FastAPI porque en el navegador no hay hilos;
se reutilizan sus rutas (patrones, parámetros y modelos de entrada).
"""

from __future__ import annotations

import inspect
import json
import os
import sys
import typing
from datetime import date, datetime
from urllib.parse import parse_qsl

sys.path[:0] = ["/app/engine", "/app/backend"]


class _Anything:
    """Objeto que acepta cualquier uso: sustituye al módulo `ssl`, que en el
    navegador no existe y que la app nunca usa (sólo lo importa `anyio`)."""

    def __getattr__(self, name):  # noqa: ANN001, ANN204
        return _Anything()

    def __call__(self, *a, **k):  # noqa: ANN002, ANN003, ANN204
        return _Anything()

    def __or__(self, other):  # noqa: ANN001, ANN204
        return self

    __ror__ = __and__ = __rand__ = __or__


class _StubModule(type(sys)):
    def __getattr__(self, name):  # noqa: ANN001, ANN204
        return type(name, (_Anything,), {})


if "ssl" not in sys.modules:
    try:
        import ssl  # noqa: F401
    except ImportError:
        sys.modules["ssl"] = _StubModule("ssl")
os.environ.setdefault("MATHLAB_CURRICULUM", "/app/curriculum")
os.makedirs("/data", exist_ok=True)

from app.curriculum import loader  # noqa: E402

loader.ROOT = __import__("pathlib").Path("/app/curriculum")
loader.get_curriculum.cache_clear()

from app.db import session as dbs  # noqa: E402

dbs.init_db("sqlite:////data/mathlab.db")

from fastapi import HTTPException  # noqa: E402
from pydantic import BaseModel, ValidationError  # noqa: E402

from app.api.routes import router  # noqa: E402

_CUR = loader.get_curriculum()  # valida y deja el currículo en caché


def _jsonable(o):  # noqa: ANN001, ANN202
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    raise TypeError(type(o))


def _call(method: str, url: str, body: str) -> tuple[int, object]:
    path, _, qs = url.partition("?")
    for route in router.routes:
        m = route.path_regex.match(path)  # type: ignore[attr-defined]
        if m and method in route.methods:  # type: ignore[attr-defined]
            break
    else:
        return 404, {"detail": "Ruta inexistente"}
    endpoint = route.endpoint  # type: ignore[attr-defined]
    hints = typing.get_type_hints(endpoint)
    params = {**dict(parse_qsl(qs)), **m.groupdict()}
    payload = json.loads(body) if body else None
    with dbs._SessionLocal() as s:  # type: ignore[misc]
        kwargs: dict[str, object] = {}
        for name in inspect.signature(endpoint).parameters:
            hint = hints.get(name)
            if name == "s":
                kwargs[name] = s
            elif name in params:
                kwargs[name] = int(params[name]) if hint is int else params[name]
            elif isinstance(hint, type) and issubclass(hint, BaseModel):
                kwargs[name] = hint.model_validate(payload or {})
        try:
            return 200, endpoint(**kwargs)
        except HTTPException as e:
            s.rollback()
            return e.status_code, {"detail": e.detail}


def handle(method: str, url: str, body: str) -> str:
    """Punto de entrada llamado desde JavaScript. Devuelve JSON: {status, data}."""
    try:
        status, data = _call(method, url, body)
    except ValidationError as e:
        status, data = 422, {"detail": "Datos no válidos: " + str(e.errors()[0].get("msg", ""))}
    except Exception as e:  # noqa: BLE001 — cualquier fallo se informa sin romper la interfaz
        status, data = 500, {"detail": f"Error interno: {e}"}
    return json.dumps({"status": status, "data": data}, default=_jsonable, ensure_ascii=False)
