"""Servidor HTTP (biblioteca estándar): rutas de la API JSON y archivos de la interfaz."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .servicios import AppError, Invalid, NotFound, Servicios, Unauthorized, User

MAX_BODY = 256 * 1024
STATIC = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/styles.css": ("styles.css", "text/css"),
}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:"
    ),
}
logger = logging.getLogger("app.http")
Route = Callable[["Handler", dict[str, Any], re.Match[str]], tuple[int, Any]]


def routes(s: Servicios) -> list[tuple[str, re.Pattern[str], bool, Route]]:
    """(método, patrón, requiere sesión, función)."""

    def entity(m: re.Match[str]) -> Any:
        found = s.dominio.entidad(m["plural"])
        if found is None:
            raise NotFound("Ruta no encontrada")
        return found

    def number(value: str) -> int:
        return int(value)

    def removed(target: Any, record_id: int, actor: User) -> tuple[int, Any]:
        s.delete(target, record_id, actor)
        return 204, None

    def q(h: Handler, name: str) -> str | None:
        return parse_qs(urlsplit(h.path).query).get(name, [None])[0]

    table: list[tuple[str, str, bool, Route]] = [
        ("GET", r"/api/health", False, lambda h, b, m: (200, {"status": "ok"})),
        ("GET", r"/api/meta", False, lambda h, b, m: (200, s.meta())),
        (
            "POST",
            r"/api/auth/register",
            False,
            lambda h, b, m: (
                201,
                s.register(
                    str(b.get("email", "")),
                    str(b.get("nombre", "")),
                    str(b.get("password", "")),
                    str(b.get("rol", "")),
                ),
            ),
        ),
        (
            "POST",
            r"/api/auth/login",
            False,
            lambda h, b, m: h.login_response(
                s.login(str(b.get("email", "")), str(b.get("password", "")))
            ),
        ),
        ("POST", r"/api/auth/logout", True, lambda h, b, m: (200, h.logout())),
        ("GET", r"/api/me", True, lambda h, b, m: (200, h.user)),
        ("GET", r"/api/stats", True, lambda h, b, m: (200, s.stats(h.actor()))),
        ("GET", r"/api/users", True, lambda h, b, m: (200, s.users(h.actor()))),
        (
            "PATCH",
            r"/api/users/(?P<id>\d+)",
            True,
            lambda h, b, m: (200, s.update_user(h.actor(), number(m["id"]), b)),
        ),
        (
            "GET",
            r"/api/(?P<plural>[a-z_]+)",
            True,
            lambda h, b, m: (
                200,
                s.list(
                    entity(m),
                    h.actor(),
                    estado=q(h, "estado"),
                    limit=int(q(h, "limit") or 100),
                    offset=int(q(h, "offset") or 0),
                ),
            ),
        ),
        (
            "POST",
            r"/api/(?P<plural>[a-z_]+)",
            True,
            lambda h, b, m: (201, s.create(entity(m), b, h.actor())),
        ),
        (
            "GET",
            r"/api/(?P<plural>[a-z_]+)/(?P<id>\d+)",
            True,
            lambda h, b, m: (200, s.get(entity(m), number(m["id"]), h.actor())),
        ),
        (
            "PATCH",
            r"/api/(?P<plural>[a-z_]+)/(?P<id>\d+)",
            True,
            lambda h, b, m: (200, s.update(entity(m), number(m["id"]), b, h.actor())),
        ),
        (
            "DELETE",
            r"/api/(?P<plural>[a-z_]+)/(?P<id>\d+)",
            True,
            lambda h, b, m: removed(entity(m), number(m["id"]), h.actor()),
        ),
        (
            "POST",
            r"/api/(?P<plural>[a-z_]+)/(?P<id>\d+)/(?P<action>[a-z_]+)",
            True,
            lambda h, b, m: (200, s.transition(entity(m), number(m["id"]), m["action"], h.actor())),
        ),
    ]
    return [(method, re.compile(pattern), auth, fn) for method, pattern, auth, fn in table]


class Handler(BaseHTTPRequestHandler):
    server_version = "App/1.0"
    servicios: Servicios
    web_dir: Path
    table: list[tuple[str, re.Pattern[str], bool, Route]]
    user: User | None = None

    def log_message(self, fmt: str, *args: Any) -> None:
        logger.info("%s %s", self.command, self.path.split("?", 1)[0])

    def actor(self) -> User:
        if self.user is None:
            raise Unauthorized("Inicia sesión")
        return self.user

    def login_response(self, result: tuple[str, User]) -> tuple[int, Any]:
        token, user = result
        return 200, {"token": token, "user": user}

    def logout(self) -> dict[str, bool]:
        self.servicios.logout(self._token())
        return {"logged_out": True}

    def _token(self) -> str:
        header = self.headers.get("Authorization", "")
        return header.removeprefix("Bearer ").strip() if header.startswith("Bearer ") else ""

    def _send(
        self,
        status: int,
        payload: Any = None,
        *,
        body: bytes | None = None,
        content_type: str = "application/json",
    ) -> None:
        data = (
            body
            if body is not None
            else (b"" if status == 204 else json.dumps(payload, ensure_ascii=False).encode())
        )
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        if status != 204:
            self.wfile.write(data)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise Invalid("Cuerpo demasiado grande")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw or b"{}")
        if not isinstance(data, dict):
            raise Invalid("Se esperaba un objeto JSON")
        return data

    def _static(self, path: str) -> bool:
        entry = STATIC.get(path)
        if entry is None or self.command != "GET":
            return False
        name, content_type = entry
        self._send(200, body=(self.web_dir / name).read_bytes(), content_type=content_type)
        return True

    def _handle(self) -> None:
        path = urlsplit(self.path).path
        try:
            if self._static(path):
                return
            for method, pattern, needs_auth, fn in self.table:
                match = pattern.fullmatch(path)
                if match is None or method != self.command:
                    continue
                self.user = None
                if needs_auth:
                    self.user = self.servicios.authenticate(self._token())
                body = self._body() if self.command in {"POST", "PATCH"} else {}
                status, payload = fn(self, body, match)
                self._send(status, payload)
                return
            self._send(404, {"error": "Ruta no encontrada"})
        except AppError as exc:
            self._send(exc.status, {"error": exc.message})
        except (json.JSONDecodeError, ValueError):
            self._send(400, {"error": "Petición mal formada"})
        except Exception:
            logger.exception("Error interno en %s %s", self.command, path)
            self._send(int(HTTPStatus.INTERNAL_SERVER_ERROR), {"error": "Error interno"})
        finally:
            self.servicios.db.release()  # una conexión por petición, siempre cerrada

    do_GET = _handle  # noqa: N815 - nombres exigidos por BaseHTTPRequestHandler
    do_POST = _handle  # noqa: N815
    do_PATCH = _handle  # noqa: N815
    do_DELETE = _handle  # noqa: N815


def create_server(
    servicios: Servicios, web_dir: Path, host: str = "127.0.0.1", port: int = 8080
) -> ThreadingHTTPServer:
    handler = type(
        "AppHandler",
        (Handler,),
        {
            "servicios": servicios,
            "web_dir": web_dir,
            "table": routes(servicios),
        },
    )
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server
