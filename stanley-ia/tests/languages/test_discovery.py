from __future__ import annotations

import sys
from pathlib import Path

from stanley.tools import ToolDiscovery, ToolRole, ToolState, py_module, tool
from tests.languages.fake_tools import make_tool

ROLE = {ToolRole.LINTER}


def test_available_with_version(tmp_path: Path) -> None:
    make_tool(tmp_path, "faketool", output="faketool version 1.2.3")
    status = ToolDiscovery(search_path=str(tmp_path)).probe(tool("fake", "Fake", ROLE, "faketool"))
    assert status.state is ToolState.AVAILABLE
    assert status.version == "1.2.3"
    assert status.path is not None
    assert "faketool" in status.path


def test_missing(tmp_path: Path) -> None:
    status = ToolDiscovery(search_path=str(tmp_path)).probe(tool("x", "X", ROLE, "no-existe"))
    assert status.state is ToolState.MISSING


def test_broken_when_no_version_and_error(tmp_path: Path) -> None:
    make_tool(tmp_path, "rota", output="oops", exit_code=3)
    status = ToolDiscovery(search_path=str(tmp_path)).probe(tool("r", "R", ROLE, "rota"))
    assert status.state is ToolState.BROKEN
    assert "3" in status.detail


def test_falls_back_to_next_candidate(tmp_path: Path) -> None:
    """Caso real: el alias 'python3' de la Microsoft Store existe pero no funciona."""
    make_tool(tmp_path, "alias-roto", exit_code=9009)
    make_tool(tmp_path, "bueno", output="Bueno 2.0.1")
    spec = tool("b", "B", ROLE, "alias-roto", "bueno")
    status = ToolDiscovery(search_path=str(tmp_path)).probe(spec)
    assert status.state is ToolState.AVAILABLE
    assert status.version == "2.0.1"


def test_timeout_marks_broken(tmp_path: Path) -> None:
    make_tool(tmp_path, "lenta", output="lenta 1.0", sleep=3)
    status = ToolDiscovery(search_path=str(tmp_path), timeout=0.5).probe(
        tool("l", "L", ROLE, "lenta")
    )
    assert status.state is ToolState.BROKEN
    assert status.detail == "tiempo agotado"


def test_java_noise_lines_are_ignored(tmp_path: Path) -> None:
    make_tool(tmp_path, "javafake", output="Picked up JAVA_TOOL_OPTIONS: -Dproxy=127.0.0.1")
    spec = tool("j", "J", ROLE, "javafake", version_pattern=r"(\d+\.\d+\.\d+)")
    status = ToolDiscovery(search_path=str(tmp_path)).probe(spec)
    assert status.state is ToolState.BROKEN  # la única "versión" estaba en la línea de ruido


def test_no_version_command_means_available_if_found(tmp_path: Path) -> None:
    make_tool(tmp_path, "sinversion")
    spec = tool("s", "S", ROLE, "sinversion", version_args=())
    status = ToolDiscovery(search_path=str(tmp_path)).probe(spec)
    assert status.state is ToolState.AVAILABLE
    assert status.version is None


def test_python_modules() -> None:
    discovery = ToolDiscovery()
    sqlite = discovery.probe(
        py_module("sqlite", "SQLite", ROLE, "sqlite3", version_attr="sqlite_version")
    )
    assert sqlite.state is ToolState.AVAILABLE
    assert sqlite.version
    pytest_status = discovery.probe(py_module("pytest", "pytest", ROLE, "pytest"))
    assert pytest_status.state is ToolState.AVAILABLE
    assert pytest_status.version
    assert discovery.probe(py_module("z", "Z", ROLE, "modulo_que_no_existe")).state is (
        ToolState.MISSING
    )


def test_probe_all_returns_every_tool(tmp_path: Path) -> None:
    make_tool(tmp_path, "uno", output="uno 1.0")
    specs = [tool("uno", "Uno", ROLE, "uno"), tool("dos", "Dos", ROLE, "dos")]
    result = ToolDiscovery(search_path=str(tmp_path)).probe_all(specs)
    assert {k: v.state for k, v in result.items()} == {
        "uno": ToolState.AVAILABLE,
        "dos": ToolState.MISSING,
    }


def test_real_current_interpreter_is_detected() -> None:
    """Prueba contra el sistema real: el intérprete que ejecuta las pruebas existe."""
    spec = tool("self", "Self", {ToolRole.INTERPRETER}, Path(sys.executable).name)
    status = ToolDiscovery(search_path=str(Path(sys.executable).parent)).probe(spec)
    assert status.state is ToolState.AVAILABLE
    assert status.version == ".".join(map(str, sys.version_info[:3]))
