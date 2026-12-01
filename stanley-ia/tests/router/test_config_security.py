"""Configuración del usuario y seguridad de credenciales."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest
from pydantic import ValidationError

from stanley.kernel import AuditLog
from stanley.router import ModelRouter, RouteRequest
from stanley.router.config import ConfigManager, RouterConfig, default_config
from stanley.router.secrets import CredentialStore, Secret, scrub
from tests.router.conftest import ENV, GROQ, RouterFactory
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, reply

# Valores de prueba (no son claves reales)
FAKE_KEY = "gsk_estoesunaclave123456"  # pragma: allowlist secret
OTHER_PROGRAM_VAR = "OPENAI_API_KEY"  # pragma: allowlist secret
URL_WITH_USER = "https://user:pass@api.example.com"  # pragma: allowlist secret
SECOND_ACCOUNT = "STANLEY_GROQ2_KEY"  # pragma: allowlist secret


def test_default_config_has_official_urls_and_everything_disabled(tmp_path: Path) -> None:
    manager = ConfigManager(tmp_path / "r" / "router.json")
    config = manager.config
    assert set(config.providers) == {
        "openai",
        "anthropic",
        "gemini",
        "deepseek",
        "groq",
        "openrouter",
        "ollama",
    }
    assert not any(p.enabled for p in config.providers.values())
    assert config.models == []  # ningún modelo inventado
    assert config.providers["ollama"].local
    assert config.providers["ollama"].api_key_env is None
    assert all(
        (p.api_key_env or "").startswith("STANLEY_")
        for n, p in config.providers.items()
        if n != "ollama"
    )
    if os.name == "posix":
        assert stat.S_IMODE(manager.path.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"api_key_env": FAKE_KEY}, "NOMBRE"),
        ({"api_key_env": OTHER_PROGRAM_VAR}, "STANLEY_"),
        ({"base_url": "http://api.example.com/v1"}, "locales"),
        ({"base_url": URL_WITH_USER}, "credenciales"),
        ({"base_url": "ftp://x"}, "http"),
    ],
)
def test_invalid_provider_config_is_rejected(change: dict[str, str], message: str) -> None:
    data = default_config().model_dump(mode="json")
    data["providers"]["groq"].update(change)
    with pytest.raises(ValidationError, match=message):
        RouterConfig.model_validate(data)


def test_multiple_accounts_of_same_provider_are_not_allowed() -> None:
    data = default_config().model_dump(mode="json")
    data["providers"]["groq"]["enabled"] = True
    data["providers"]["groq2"] = {**data["providers"]["groq"], "api_key_env": SECOND_ACCOUNT}
    with pytest.raises(ValidationError, match="varias cuentas"):
        RouterConfig.model_validate(data)


def test_free_model_requires_terms_and_capabilities_are_validated() -> None:
    data = default_config().model_dump(mode="json")
    data["models"] = [{"provider": "groq", "model_id": "x", "free": True}]
    with pytest.raises(ValidationError, match="free_terms_url"):
        RouterConfig.model_validate(data)
    data["models"] = [{"provider": "groq", "model_id": "x", "capabilities": ["telepatia"]}]
    with pytest.raises(ValidationError, match="desconocidas"):
        RouterConfig.model_validate(data)


def test_config_with_a_key_value_is_never_saved(tmp_path: Path) -> None:
    manager = ConfigManager(tmp_path / "router.json")
    data = default_config().model_dump(mode="json")
    data["providers"]["groq"]["label"] = (
        "mi clave gsk_abcdefghijklmnop1234"  # pragma: allowlist secret
    )
    with pytest.raises(ValueError, match="clave"):
        manager.update(data)
    assert "gsk_" not in manager.path.read_text()


def test_only_stanley_prefixed_variables_are_used() -> None:
    store = CredentialStore(ENV)
    assert store.get("ANTHROPIC_API_KEY") is None  # clave de otro programa: no se usa
    secret = store.get("STANLEY_GROQ_API_KEY")
    assert secret is not None
    assert repr(secret) == "Secret(***)"
    assert str(secret) == "Secret(***)"
    assert "gsk_" not in store.scrub(f"error con {secret.reveal()}")
    assert scrub("Authorization: Bearer abcdefghijklmnop") == "Authorization: ***"
    # sin falsos positivos dentro de otras palabras (hallado por el Security Agent)
    for text in ("task_completed", "task-completed-ok", "desk_manager_v2", "flask-sqlalchemy"):
        assert scrub(text) == text
    assert scrub("clave sk_live_abcdefghij1234") == "clave ***"  # pragma: allowlist secret
    assert isinstance(Secret("x"), Secret)


def test_secrets_never_reach_status_usage_audit_or_errors(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, tmp_path: Path
) -> None:
    rt = make_router(enable=("groq",))
    http.on("GET", f"{GROQ}/models", reply(200, {"data": [{"id": "m1", "context_window": 8192}]}))
    rt.refresh()
    # el proveedor devuelve un error que repite la clave: no debe salir en ningún sitio
    echoed = reply(401, {"error": {"message": f"Invalid key {ENV['STANLEY_GROQ_API_KEY']}"}})
    http.on("POST", f"{GROQ}/chat/completions", echoed)
    result = rt.route(RouteRequest(prompt="hola"))
    assert result["status"] == "failed"
    everything = (
        json.dumps(
            [result, rt.status(), rt.usage.history(), rt.health.history(), rt.providers.describe()]
        )
        + (tmp_path / "audit.jsonl").read_text()
    )
    for value in ENV.values():
        assert value not in everything
    assert http.calls[-1].headers["Authorization"].startswith("Bearer gsk_")  # sí se envía


def test_disabled_or_unconfigured_providers_are_never_called(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = make_router(enable=("groq",), environ={})
    report = rt.refresh()
    assert report["providers"] == {}
    described = {p["name"]: p for p in rt.providers.describe()}
    assert "falta la clave" in described["groq"]["reason"]
    assert described["groq"]["credential_configured"] is False
    assert "deshabilitado" in described["openai"]["reason"]
    result = rt.route(RouteRequest(prompt="hola"))
    assert result["status"] == "failed"
    assert "No hay ningún proveedor utilizable" in result["message"]
    assert http.calls == []  # no se simula ni se inventa ninguna conexión


def test_malformed_requests_are_rejected() -> None:
    with pytest.raises(ValidationError):
        RouteRequest(prompt="a", messages=[{"role": "user", "content": "b"}])  # type: ignore[list-item]
    with pytest.raises(ValidationError):
        RouteRequest()
    with pytest.raises(ValidationError, match="task_type"):
        RouteRequest(prompt="a", task_type="hackear")
    with pytest.raises(ValidationError, match="specific"):
        RouteRequest(prompt="a", strategy="specific")
    with pytest.raises(ValidationError):
        RouteRequest(prompt="a", max_tokens=10**9)
    with pytest.raises(ValidationError):
        RouteRequest.model_validate({"prompt": "a", "inyectado": True})


def test_router_files_are_private(tmp_path: Path) -> None:
    rt = ModelRouter(tmp_path / "router", audit=AuditLog(tmp_path / "a.jsonl"), environ={})
    rt.close()
    if os.name == "posix":
        for name in ("router.json", "router.db"):
            assert stat.S_IMODE((tmp_path / "router" / name).stat().st_mode) == 0o600
