"""Transporte HTTP real (contra un servidor local de verdad) y cabeceras de límites."""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from stanley.router.config import default_config
from stanley.router.models import ErrorKind, ModelInfo, ProviderError
from stanley.router.ratelimit import RateLimitManager, _seconds
from stanley.router.transport import TransportError, UrllibTransport


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        return

    def do_GET(self) -> None:
        if self.path == "/slow":
            time.sleep(1.5)
        status = 404 if self.path == "/missing" else 200
        body = json.dumps({"path": self.path, "auth": self.headers.get("Authorization")}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-RateLimit-Remaining-Requests", "5")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        received = json.loads(self.rfile.read(length))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"echo": received}).encode())


@pytest.fixture
def server() -> Iterator[str]:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()
    thread.join()


def test_real_http_get_post_and_errors(server: str) -> None:
    transport = UrllibTransport()
    ok = transport.request("GET", f"{server}/x", headers={"Authorization": "Bearer t"}, timeout_s=5)
    assert ok.status == 200
    assert ok.json() == {"path": "/x", "auth": "Bearer t"}
    assert ok.headers["x-ratelimit-remaining-requests"] == "5"  # cabeceras en minúsculas
    posted = transport.request("POST", f"{server}/p", headers={}, body={"a": 1}, timeout_s=5)
    assert posted.json() == {"echo": {"a": 1}}
    missing = transport.request("GET", f"{server}/missing", headers={}, timeout_s=5)
    assert missing.status == 404  # los errores HTTP se devuelven para clasificarlos
    with pytest.raises(TransportError) as err:
        transport.request("GET", f"{server}/slow", headers={}, timeout_s=0.3)
    assert err.value.kind == "timeout"


def test_connection_refused() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with pytest.raises(TransportError) as err:
        # Windows reintenta ~2 s antes de rechazar un puerto cerrado: margen amplio
        UrllibTransport().request("GET", f"http://127.0.0.1:{port}/", headers={}, timeout_s=10)
    assert err.value.kind == "connection"


def test_rate_limit_headers_and_escalation() -> None:
    assert _seconds("6m0s") == 360.0
    assert _seconds("1.5s") == 1.5
    assert _seconds("2") == 2.0
    assert _seconds("") is None
    assert _seconds("abc") is None
    now = [0.0]
    limits = RateLimitManager(lambda: now[0])
    model = ModelInfo(key="groq/m", name="m", provider="groq", model_id="m")
    provider = default_config().providers["groq"]
    limits.on_success(
        model, {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "20s"}
    )
    assert "0 peticiones restantes" in (
        limits.blocked(model, provider, est_tokens=1, requests_today=0) or ""
    )
    now[0] += 21
    assert limits.blocked(model, provider, est_tokens=1, requests_today=0) is None
    waits = [limits.on_error(model, ProviderError(ErrorKind.RATE_LIMIT, "x")) for _ in range(4)]
    assert waits == [30.0, 120.0, 600.0, 600.0]  # creciente y acotado
    quota = limits.on_error(model, ProviderError(ErrorKind.QUOTA_EXHAUSTED, "q"))
    assert quota == 3600.0
    assert limits.on_error(model, ProviderError(ErrorKind.AUTH, "a")) is None
    limits.clear("provider:groq")
    assert [c["scope"] for c in limits.status()] == ["model:groq/m"]


def test_known_token_limit() -> None:
    limits = RateLimitManager(lambda: 0.0)
    provider = (
        default_config()
        .providers["groq"]
        .model_copy(
            update={
                "limits": default_config()
                .providers["groq"]
                .limits.model_copy(update={"tokens_per_minute": 1000})
            }
        )
    )
    model = ModelInfo(key="groq/m", name="m", provider="groq", model_id="m")
    limits.record(model, 900)
    reason = limits.blocked(model, provider, est_tokens=200, requests_today=0)
    assert reason is not None
    assert "tokens/minuto" in reason
