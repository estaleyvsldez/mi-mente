from __future__ import annotations

from pathlib import Path

import pytest

from stanley.kernel import ConfigError
from stanley.kernel.env import default_env_file, load_dotenv, parse_dotenv


def test_parse_formats() -> None:
    text = """
    # comentario
    A=1
    export B = dos
    C="con espacios # no es comentario"
    D='simple'
    E=valor  # comentario final
    F=
    """
    assert parse_dotenv(text) == {
        "A": "1",
        "B": "dos",
        "C": "con espacios # no es comentario",
        "D": "simple",
        "E": "valor",
        "F": "",
    }


@pytest.mark.parametrize("bad", ["SIN_IGUAL", "1MAL=x", "con espacio=x", "=x"])
def test_parse_rejects_invalid_lines(bad: str) -> None:
    with pytest.raises(ConfigError, match=":1:"):
        parse_dotenv(bad)


def test_load_never_overrides_real_environment(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("STANLEY_LOG_LEVEL=DEBUG\nNUEVA=si\n", encoding="utf-8")
    environ = {"STANLEY_LOG_LEVEL": "ERROR"}
    loaded = load_dotenv(env_file, environ)
    assert loaded == ["NUEVA"]
    assert environ == {"STANLEY_LOG_LEVEL": "ERROR", "NUEVA": "si"}
    assert load_dotenv(env_file, environ, override=True) == ["STANLEY_LOG_LEVEL", "NUEVA"]
    assert environ["STANLEY_LOG_LEVEL"] == "DEBUG"


def test_load_returns_names_not_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("API_KEY=sk-secreta\n", encoding="utf-8")
    environ: dict[str, str] = {}
    assert load_dotenv(env_file, environ) == ["API_KEY"]
    assert "sk-secreta" not in repr(load_dotenv(env_file, {}))


def test_missing_file_and_bom(tmp_path: Path) -> None:
    assert load_dotenv(tmp_path / "no-existe", {}) == []
    env_file = tmp_path / ".env"
    env_file.write_bytes("\ufeffX=1\n".encode())  # BOM típico del Bloc de notas
    environ: dict[str, str] = {}
    load_dotenv(env_file, environ)
    assert environ == {"X": "1"}


def test_default_env_file() -> None:
    assert default_env_file({}) == Path(".env")
    assert default_env_file({"STANLEY_ENV_FILE": "/x/y.env"}) == Path("/x/y.env")


def test_example_file_has_no_real_values() -> None:
    example = Path(__file__).resolve().parents[2] / ".env.example"
    values = parse_dotenv(example.read_text(encoding="utf-8"))
    assert all("KEY" not in k and "TOKEN" not in k and "SECRET" not in k for k in values)
