"""Transporte HTTP mínimo con la biblioteca estándar (sin dependencias nuevas).

:class:`HttpTransport` es la interfaz; :class:`UrllibTransport` la implementación real. Las
pruebas inyectan un transporte simulado (solo en ``tests/``). Respuesta limitada a 8 MB.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

MAX_BODY = 8 * 1024 * 1024
USER_AGENT = "STANLEY-IA-router/0.9"


@dataclass(frozen=True)
class HttpResult:
    status: int
    headers: dict[str, str]
    body: bytes
    elapsed_ms: float

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))


class TransportError(Exception):
    def __init__(self, kind: str, message: str) -> None:  # kind: timeout | connection
        super().__init__(message)
        self.kind = kind


class HttpTransport(Protocol):
    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        body: dict[str, Any] | None = None,
        timeout_s: float,
    ) -> HttpResult: ...


class UrllibTransport:
    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        body: dict[str, Any] | None = None,
        timeout_s: float,
    ) -> HttpResult:
        data = None if body is None else json.dumps(body).encode("utf-8")
        all_headers = {"User-Agent": USER_AGENT, "Accept": "application/json", **headers}
        if data is not None:
            all_headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=all_headers, method=method)  # noqa: S310
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310 - URL validada
                raw = resp.read(MAX_BODY + 1)
                status, resp_headers = resp.status, dict(resp.headers.items())
        except urllib.error.HTTPError as exc:
            raw = exc.read(MAX_BODY + 1) if exc.fp else b""
            status, resp_headers = exc.code, dict(exc.headers.items()) if exc.headers else {}
            exc.close()
        except TimeoutError as exc:
            raise TransportError("timeout", f"Sin respuesta en {timeout_s:g} s") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise TransportError("timeout", f"Sin respuesta en {timeout_s:g} s") from exc
            raise TransportError("connection", f"No se pudo conectar: {exc.reason}") from exc
        except (ConnectionError, OSError) as exc:
            raise TransportError("connection", f"No se pudo conectar: {exc}") from exc
        if len(raw) > MAX_BODY:
            raise TransportError("connection", "Respuesta demasiado grande")
        elapsed = (time.perf_counter() - start) * 1000
        return HttpResult(status, {k.lower(): v for k, v in resp_headers.items()}, raw, elapsed)
