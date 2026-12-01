from __future__ import annotations

from pathlib import Path

import pytest

from stanley.cyber.targets import TargetError, TargetKind, covered_by, parse_target


@pytest.mark.parametrize(
    ("raw", "kind", "value"),
    [
        ("local", TargetKind.LOCAL, "local"),
        ("host:127.0.0.1", TargetKind.HOST, "127.0.0.1"),
        ("host:Servidor.LAN.", TargetKind.HOST, "servidor.lan"),
        ("cidr:192.168.1.0/28", TargetKind.CIDR, "192.168.1.0/28"),
        ("url:http://127.0.0.1:8765", TargetKind.URL, "http://127.0.0.1:8765/"),
    ],
)
def test_valid_targets(raw: str, kind: TargetKind, value: str) -> None:
    target = parse_target(raw)
    assert (target.kind, target.value) == (kind, value)


@pytest.mark.parametrize(
    "raw",
    [
        "cidr:0.0.0.0/0",
        "cidr:10.0.0.0/16",  # demasiado grande
        "host:0.0.0.0",
        "host:255.255.255.255",
        "host:224.0.0.1",  # multidifusión
        "host:*.ejemplo.com",
        "url:ftp://127.0.0.1/",
        "url:http://usuario:clave@127.0.0.1/",  # pragma: allowlist secret
        "planeta:tierra",
        "sin-formato",
        "path:",
    ],
)
def test_invalid_targets(raw: str) -> None:
    with pytest.raises(TargetError):
        parse_target(raw)


def test_public_detection() -> None:
    assert not parse_target("host:192.168.1.5").is_public
    assert not parse_target("url:http://localhost:8000/").is_public
    assert parse_target("host:8.8.8.8").is_public
    assert parse_target("host:ejemplo.com").is_public  # nombre externo: se trata como público


def test_coverage_rules(tmp_path: Path) -> None:
    net = parse_target("cidr:192.168.1.0/28")
    assert covered_by(parse_target("host:192.168.1.5"), net)
    assert not covered_by(parse_target("host:192.168.1.20"), net)
    site = parse_target("url:http://127.0.0.1:8765/api/")
    assert covered_by(parse_target("url:http://127.0.0.1:8765/api/v1/health"), site)
    assert not covered_by(parse_target("url:http://127.0.0.1:8765/admin"), site)
    assert not covered_by(parse_target("url:http://127.0.0.1:9999/api/"), site)
    host = parse_target("host:127.0.0.1")
    assert covered_by(parse_target("url:http://127.0.0.1:1234/x"), host)
    folder = parse_target(f"path:{tmp_path}")
    assert covered_by(parse_target(f"path:{tmp_path / 'a' / 'b.log'}"), folder)
    assert not covered_by(parse_target(f"path:{tmp_path / '..' / 'otro'}"), folder)


def test_symlink_cannot_escape_authorized_folder(tmp_path: Path) -> None:
    allowed = tmp_path / "permitida"
    allowed.mkdir()
    outside = tmp_path / "secreta"
    outside.mkdir()
    link = allowed / "enlace"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("el sistema no permite crear enlaces simbólicos")
    assert not covered_by(parse_target(f"path:{link}"), parse_target(f"path:{allowed}"))
