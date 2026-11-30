from __future__ import annotations

from pathlib import Path

import pytest

from stanley.kernel import AuditLog, PermissionPolicy, Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings.load({"STANLEY_HOME": str(tmp_path / "home")})


@pytest.fixture
def audit(tmp_path: Path) -> AuditLog:
    return AuditLog(tmp_path / "audit" / "audit.jsonl")


@pytest.fixture
def policy() -> PermissionPolicy:
    return PermissionPolicy.with_defaults()


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ninguna prueba debe escribir en el ~/.stanley real."""
    monkeypatch.setenv("STANLEY_HOME", str(tmp_path / "stanley-home"))
