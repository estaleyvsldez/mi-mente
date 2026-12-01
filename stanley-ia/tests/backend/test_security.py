from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from stanley.backend.api import create_app
from stanley.kernel import AuditLog, ConfigError
from tests.backend.conftest import API, MakeSettings, authenticate, data

TOKEN = "token-de-prueba-suficientemente-largo"  # noqa: S105  # pragma: allowlist secret


def test_cors_only_for_configured_origins(make_settings: MakeSettings) -> None:
    settings = make_settings(STANLEY_CORS_ORIGINS="http://localhost:5173")
    with TestClient(create_app(settings)) as client:
        allowed = client.get(f"{API}/health", headers={"Origin": "http://localhost:5173"})
        assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
        denied = client.get(f"{API}/health", headers={"Origin": "https://malicioso.example"})
        assert "access-control-allow-origin" not in denied.headers


def test_cors_wildcard_and_bad_origins_rejected(make_settings: MakeSettings) -> None:
    with pytest.raises(ConfigError, match="no admite"):
        make_settings(STANLEY_CORS_ORIGINS="*")
    with pytest.raises(ConfigError, match="inválido"):
        make_settings(STANLEY_CORS_ORIGINS="localhost:5173")


def test_rate_limit(make_settings: MakeSettings) -> None:
    with TestClient(create_app(make_settings(STANLEY_RATE_LIMIT_PER_MINUTE=5))) as client:
        authenticate(client)  # 2 peticiones (configurar propietario e iniciar sesión)
        codes = [client.get(f"{API}/projects").status_code for _ in range(4)]
        assert codes == [200, 200, 200, 429]
        limited = client.get(f"{API}/projects")
        assert int(limited.headers["retry-after"]) >= 1
        assert limited.json()["error"]["code"] == "rate_limited"
        assert client.get(f"{API}/health").status_code == 200  # la salud no se limita


def test_body_size_limit(make_settings: MakeSettings) -> None:
    with TestClient(create_app(make_settings(STANLEY_MAX_BODY_BYTES=2048))) as client:
        authenticate(client)
        big = {"slug": "x1", "name": "x", "description": "a" * 5000}
        response = client.post(f"{API}/projects", json=big)
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "payload_too_large"


def test_token_required_when_configured(make_settings: MakeSettings) -> None:
    settings = make_settings(STANLEY_API_TOKEN=TOKEN)
    with TestClient(create_app(settings)) as client:
        assert client.get(f"{API}/health").status_code == 200  # pública
        missing = client.get(f"{API}/projects")
        assert missing.status_code == 401
        assert missing.headers["www-authenticate"] == "Bearer"
        wrong = client.get(f"{API}/projects", headers={"Authorization": "Bearer otro"})
        assert wrong.status_code == 401
        client.headers["Authorization"] = f"Bearer {TOKEN}"
        authenticate(client)  # Bloque 12: además del token, una sesión válida
        good = client.get(f"{API}/projects")
        assert good.status_code == 200
    events = [r.event for r in AuditLog(settings.kernel.audit_path).records()]
    assert events.count("backend.auth_failed") == 2
    assert TOKEN not in settings.kernel.audit_path.read_text(encoding="utf-8")


def test_network_exposure_requires_token(make_settings: MakeSettings) -> None:
    with pytest.raises(ConfigError, match="STANLEY_API_TOKEN"):
        make_settings(STANLEY_API_HOST="0.0.0.0")
    with pytest.raises(ConfigError, match="24"):
        make_settings(STANLEY_API_TOKEN="corto")  # noqa: S106
    assert make_settings(STANLEY_API_HOST="0.0.0.0", STANLEY_API_TOKEN=TOKEN)


def test_token_never_exposed(make_settings: MakeSettings) -> None:
    settings = make_settings(STANLEY_API_TOKEN=TOKEN)
    assert TOKEN not in repr(settings)
    with TestClient(create_app(settings)) as client:
        client.headers["Authorization"] = f"Bearer {TOKEN}"
        authenticate(client)
        status = client.get(f"{API}/status")
        assert TOKEN not in status.text
        assert data(status)["config"]["auth_required"] is True


def test_sql_injection_attempts_are_inert(make_settings: MakeSettings) -> None:
    with TestClient(create_app(make_settings())) as client:
        authenticate(client)
        evil = "x' OR '1'='1"
        assert client.get(f"{API}/projects/{evil}").status_code == 404
        assert client.get(f"{API}/activity", params={"entity_type": evil}).json()["data"] == []
        assert client.get(f"{API}/settings/{evil}").status_code == 422
