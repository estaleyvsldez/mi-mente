"""``stanley security``: propietario, contraseña, desbloqueo y estado (base de datos real)."""

from __future__ import annotations

from pathlib import Path

import pytest

from stanley.cli import main


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STANLEY_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("STANLEY_DATABASE_URL", f"sqlite:///{(tmp_path / 'c.db').as_posix()}")
    monkeypatch.setenv("STANLEY_SCRYPT_N", "16384")
    monkeypatch.setenv("CLAVE_PRUEBA", "clave-de-la-cli-12345")  # pragma: allowlist secret


def test_cli_bootstrap_password_unlock_status(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["security", "status"]) == 0
    assert "configurado : NO" in capsys.readouterr().out
    assert main(["security", "bootstrap", "ana", "--password-env", "CLAVE_PRUEBA"]) == 0
    assert main(["security", "bootstrap", "eva", "--password-env", "CLAVE_PRUEBA"]) == 1
    assert main(["security", "set-password", "ana", "--password-env", "CLAVE_PRUEBA"]) == 0
    assert main(["security", "unlock", "ana"]) == 0
    with pytest.raises(SystemExit, match="No existe"):
        main(["security", "unlock", "nadie"])
    with pytest.raises(SystemExit, match="vacía"):
        main(["security", "set-password", "ana", "--password-env", "NO_EXISTE"])
    assert main(["security", "status"]) == 0
    out = capsys.readouterr().out
    assert "configurado : sí" in out
    assert "clave-de-la-cli-12345" not in out
