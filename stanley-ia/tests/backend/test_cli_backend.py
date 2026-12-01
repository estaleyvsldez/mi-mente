from __future__ import annotations

from pathlib import Path

import pytest

from stanley.cli import main


def test_cli_migrate_and_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("STANLEY_DATABASE_URL", f"sqlite:///{(tmp_path / 'c.db').as_posix()}")
    assert main(["backend", "status"]) == 1  # sin migrar
    assert main(["backend", "migrate"]) == 0
    assert "(vacía) -> 0006_desarrollo" in capsys.readouterr().out
    assert main(["backend", "status"]) == 0
    out = capsys.readouterr().out
    assert "0006_desarrollo / head 0006_desarrollo" in out
    assert "projects" in out


def test_cli_cyber_read_only_commands(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cyber", "checks"]) == 0
    assert "tcp_ports" in capsys.readouterr().out
    assert main(["cyber", "status"]) == 0
    assert '"module": "STANLEY CYBER"' in capsys.readouterr().out
