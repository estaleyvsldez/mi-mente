from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from stanley import __version__
from stanley.cli import main
from stanley.kernel import ConfigError, Kernel, Settings


def test_settings_from_env(tmp_path: Path) -> None:
    s = Settings.load({"STANLEY_HOME": str(tmp_path), "STANLEY_LOG_LEVEL": "debug"})
    assert s.home == tmp_path.resolve()
    assert s.log_level == "DEBUG"
    assert s.db_path == s.home / "stanley.db"


def test_settings_from_toml(tmp_path: Path) -> None:
    (tmp_path / "config.toml").write_text('[kernel]\nlog_level = "warning"\n', encoding="utf-8")
    assert Settings.load({"STANLEY_HOME": str(tmp_path)}).log_level == "WARNING"


def test_settings_invalid(tmp_path: Path) -> None:
    (tmp_path / "config.toml").write_text("esto no es toml [", encoding="utf-8")
    with pytest.raises(ConfigError):
        Settings.load({"STANLEY_HOME": str(tmp_path)})
    with pytest.raises(ConfigError):
        Settings.load({"STANLEY_HOME": str(tmp_path / "otro"), "STANLEY_LOG_LEVEL": "nada"})


def test_kernel_open_creates_dirs(settings: Settings) -> None:
    with Kernel.open(settings) as kernel:
        assert kernel.settings.audit_path.parent.is_dir()
        assert kernel.settings.workspaces_dir.is_dir()


def test_cli_doctor(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["dev", "doctor"]) == 0
    out = capsys.readouterr().out
    assert "Almacenamiento: OK" in out
    assert "Auditoría   : OK" in out


def test_cli_audit_verify_detects_tampering(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["dev", "doctor"]) == 0
    assert main(["audit", "verify"]) == 0
    path = Settings.load().audit_path
    path.write_text(
        path.read_text(encoding="utf-8").replace("system.doctor", "hackeado"), encoding="utf-8"
    )
    assert main(["audit", "verify"]) == 2
    assert "ALTERADA" in capsys.readouterr().err


def test_cli_permissions_and_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["permissions"]) == 0
    assert "git.push" in capsys.readouterr().out
    assert main([]) == 1


def test_module_entrypoint_version() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "stanley", "--version"],
        capture_output=True,
        text=True,
        check=False,
        cwd=Path(__file__).resolve().parents[2],
        env={
            "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src"),
            "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", ""),
        },
    )
    assert result.returncode == 0
    assert __version__ in result.stdout


def test_cli_languages_and_tools(capsys: pytest.CaptureFixture[str]) -> None:
    import json

    assert main(["dev", "languages", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    python = next(item for item in data if item["id"] == "python")
    assert python["state"] in {"completo", "parcial"}  # quien ejecuta las pruebas tiene Python
    assert len(data) == 16
    assert main(["dev", "tools"]) == 0
    out = capsys.readouterr().out
    assert "sqlite" in out
    assert "Instantánea guardada" in out
