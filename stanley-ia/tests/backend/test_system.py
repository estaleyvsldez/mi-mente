from __future__ import annotations

from fastapi.testclient import TestClient

from stanley import __version__
from tests.backend.conftest import API, data


def test_backend_starts_and_reports_health(client: TestClient) -> None:
    response = client.get(f"{API}/health")
    assert response.status_code == 200
    health = data(response)
    assert health["status"] == "ok"
    assert health["database"]["status"] == "ok"
    assert health["database"]["engine"] == "sqlite"


def test_version_and_schema_at_head(client: TestClient) -> None:
    version = data(client.get(f"{API}/version"))
    assert version["version"] == __version__
    assert version["api_version"] == "v1"
    assert version["schema_revision"] == version["schema_head"] == "0008_media"


def test_status_reports_services_and_modules_honestly(client: TestClient) -> None:
    status = data(client.get(f"{API}/status"))
    assert status["status"] == "ok"
    assert status["migrations"]["up_to_date"] is True
    assert status["counts"]["startups"] == 1
    names = {m["name"] for m in status["modules"]}
    assert names == {
        "core",
        "model_router",
        "memory",
        "mission_engine",
        "computer",
        "dev",
        "quant",
        "media",
        "brain_lab",
        "cyber",
    }
    by_name = {m["name"]: m["status"] for m in status["modules"]}
    assert by_name.pop("cyber") == "available"  # implementación real registrada
    assert by_name.pop("core") == "available"  # STANLEY CORE (Bloque 7)
    assert by_name.pop("model_router") == "available"  # STANLEY MODEL ROUTER (Bloque 8)
    assert by_name.pop("memory") == "available"  # STANLEY MEMORY (Bloque 9)
    assert by_name.pop("mission_engine") == "available"  # MISSION ENGINE (Bloque 10)
    assert by_name.pop("computer") == "available"  # COMPUTER ENGINE (Bloque 11)
    assert by_name.pop("dev") == "available"  # STANLEY DEV (Bloque 13)
    assert by_name.pop("quant") == "available"  # STANLEY QUANT (Bloque 14)
    assert by_name.pop("media") == "available"  # STANLEY MEDIA (Bloque 15)
    assert set(by_name.values()) == {"not_implemented"}


def test_status_does_not_expose_sensitive_configuration(client: TestClient) -> None:
    text = client.get(f"{API}/status").text
    for forbidden in ("sqlite:///", "home", "api_token", "STANLEY_HOME"):
        assert forbidden not in text


def test_api_versions_and_openapi_docs(client: TestClient) -> None:
    assert data(client.get("/api"))["versions"] == ["v1"]
    schema = client.get("/api/openapi.json").json()
    assert f"{API}/projects" in schema["paths"]
    assert client.get("/api/docs").status_code == 200


def test_request_id_and_security_headers(client: TestClient) -> None:
    response = client.get(f"{API}/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["x-request-id"] == "abc-123"
    assert response.json()["meta"]["request_id"] == "abc-123"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    forged = client.get(f"{API}/health", headers={"X-Request-ID": "<script>"})
    assert forged.headers["x-request-id"] != "<script>"


def test_startup_event_recorded(client: TestClient) -> None:
    events = data(client.get(f"{API}/system/events", params={"kind": "startup"}))
    assert len(events) == 1
    assert events[0]["details"]["startup_number"] == 1
