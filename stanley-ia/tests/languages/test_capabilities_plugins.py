from __future__ import annotations

from pathlib import Path

import pytest

from stanley.catalog import Catalog
from stanley.kernel import Kernel, Settings
from stanley.languages import builtin
from stanley.languages.capabilities import LanguageState, assess
from stanley.plugins import ENV_PLUGINS, load_plugins, load_reference
from stanley.tools import ToolDiscovery, ToolRole, ToolState, ToolStatus
from stanley.tools.service import SNAPSHOT_COLLECTION, build_catalog, discover


def _catalog() -> Catalog:
    c = Catalog()
    builtin.register(c)
    return c


def _ok(*ids: str) -> dict[str, ToolStatus]:
    return {i: ToolStatus(i, ToolState.AVAILABLE, f"/x/{i}", "1.0") for i in ids}


def _state(caps: list, language: str) -> LanguageState:  # type: ignore[type-arg]
    return next(c.state for c in caps if c.language.id == language)


def test_assess_states() -> None:
    catalog = _catalog()
    caps = assess(catalog, _ok("python", "ruff", "mypy", "pytest", "pip", "pdb"))
    assert _state(caps, "python") is LanguageState.COMPLETE
    caps = assess(catalog, _ok("python"))
    python = next(c for c in caps if c.language.id == "python")
    assert python.state is LanguageState.PARTIAL
    assert ToolRole.LINTER in python.missing_roles
    assert _state(caps, "rust") is LanguageState.UNAVAILABLE


def test_broken_tools_do_not_count() -> None:
    statuses = {"python": ToolStatus("python", ToolState.BROKEN, "/x", None, "falla")}
    assert _state(assess(_catalog(), statuses), "python") is LanguageState.UNAVAILABLE


def test_plugin_from_env_adds_language_without_touching_core() -> None:
    catalog = _catalog()
    results = load_plugins(catalog, {ENV_PLUGINS: "tests.plugins_fixture.zig_plugin:register"})
    assert [r.ok for r in results] == [True]
    assert catalog.language("zig").name == "Zig"
    assert [lang.id for lang in catalog.languages_for_path("build.zig")] == ["zig"]
    assert catalog.problems() == []


def test_broken_plugin_is_reported_not_fatal() -> None:
    catalog = _catalog()
    env = {ENV_PLUGINS: "tests.plugins_fixture.zig_plugin:broken, no.existe:x, sin_dos_puntos"}
    results = load_plugins(catalog, env)
    assert [r.ok for r in results] == [False, False, False]
    assert "RuntimeError" in results[0].error


def test_entry_point_plugins(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.plugins_fixture import zig_plugin

    class FakeEntryPoint:
        name = "zig"

        def load(self) -> object:
            return zig_plugin.register

    monkeypatch.setattr("stanley.plugins.metadata.entry_points", lambda group: [FakeEntryPoint()])
    catalog = _catalog()
    assert [r.ok for r in load_plugins(catalog, {})] == [True]
    assert catalog.language("zig")


def test_load_reference_validation() -> None:
    with pytest.raises(ValueError, match="modulo:funcion"):
        load_reference("sin-dos-puntos")
    with pytest.raises(TypeError):
        load_reference("stanley.plugins:ENV_PLUGINS")


def test_discover_service_stores_snapshot_and_audits(settings: Settings, tmp_path: Path) -> None:
    catalog, _ = build_catalog(external=False)
    with Kernel.open(settings) as kernel:
        report = discover(kernel, catalog, discovery=ToolDiscovery(search_path=str(tmp_path)))
        assert report.statuses["git"].state is ToolState.MISSING  # PATH vacío
        assert report.statuses["sqlite"].state is ToolState.AVAILABLE  # módulo de Python
        snapshot = kernel.store.get(SNAPSHOT_COLLECTION, report.snapshot_id)
        assert snapshot is not None
        assert snapshot.data["summary"]["languages"]["sin herramienta"] >= 1
        events = [r.event for r in kernel.audit.records()]
        assert events == ["permission.decision", "tools.discovery"]
        assert kernel.audit.verify().ok
