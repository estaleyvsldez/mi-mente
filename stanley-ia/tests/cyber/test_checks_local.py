from __future__ import annotations

import os
import socket
import stat
import sys
from pathlib import Path

import pytest

from stanley.cyber import CyberService
from stanley.cyber.checks.config_review import parse_sshd
from stanley.cyber.checks.permissions import _effective_mode, _inspect, _reach
from stanley.cyber.checks.services import parse_netstat, parse_proc_net
from stanley.cyber.models import OperationClass
from tests.cyber.conftest import authorize, titles

P_LOCAL = OperationClass.PASSIVE_LOCAL
PROC_TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid
   0: 0100007F:1F95 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000
   1: 00000000:0016 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0
   2: 0100007F:9C40 0100007F:1F95 01 00000000:00000000 00:00000000 00000000  1000
"""
PROC_TCP6 = """  sl  local_address                         remote_address                        st
   0: 00000000000000000000000001000000:0050 00000000000000000000000000000000:0000 0A
"""
NETSTAT = """
Conexiones activas
  Proto  Dirección local        Dirección remota       Estado           PID
  TCP    0.0.0.0:135            0.0.0.0:0              ESCUCHANDO       1012
  TCP    127.0.0.1:8765         0.0.0.0:0              LISTENING        4321
  TCP    192.168.1.20:50000     52.1.2.3:443           ESTABLISHED      999
  TCP    [::]:445               [::]:0                 ESCUCHANDO       4
  UDP    0.0.0.0:5353           *:*                                     2000
"""


def test_parse_proc_net_ipv4_and_ipv6() -> None:
    listeners = parse_proc_net(PROC_TCP, "tcp") + parse_proc_net(PROC_TCP6, "tcp")
    found = {(item.address, item.port, item.exposure) for item in listeners}
    assert found == {
        ("127.0.0.1", 8085, "loopback"),
        ("0.0.0.0", 22, "all_interfaces"),
        ("::1", 80, "loopback"),
    }


def test_parse_netstat_is_language_independent() -> None:
    found = {(i.proto, i.address, i.port, i.pid) for i in parse_netstat(NETSTAT)}
    assert found == {
        ("tcp", "0.0.0.0", 135, 1012),
        ("tcp", "127.0.0.1", 8765, 4321),
        ("tcp", "::", 445, 4),
        ("udp", "0.0.0.0", 5353, 2000),
    }


@pytest.mark.skipif(
    not (sys.platform.startswith("linux") or sys.platform == "win32"),
    reason="plataforma no soportada",
)
def test_exposed_services_detects_real_listener(service: CyberService) -> None:
    sock = socket.socket()
    sock.bind(("0.0.0.0", 0))
    sock.listen()
    port = sock.getsockname()[1]
    try:
        auth = authorize(service, ["local"], [P_LOCAL])
        run = service.run_check("exposed_services", "local", auth.id, actor="t")
    finally:
        sock.close()
    assert run["status"] == "completed", run.get("error")
    assert any(
        item["port"] == port and item["exposure"] == "all_interfaces"
        for item in run["inventory"]["listeners"]
    )
    assert any(str(port) in title for title in titles(service, run))
    assert {a["kind"] for a in run["actions"]} & {"read_file", "run_command"}


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_permission_rules_when_reachable() -> None:
    reachable = (True, True)

    def check(name: str, mode: int) -> str | None:
        finding = _inspect(Path("/x") / name, _effective_mode(stat.S_IFREG | mode, reachable))
        return None if finding is None else finding.title

    assert check(".env", 0o644) == "Archivo sensible legible por otros usuarios"
    assert check("abierto.txt", 0o666) == "Escribible por cualquier usuario"
    assert check("bin", 0o755 | stat.S_ISUID) == "Archivo con setuid/setgid"
    assert check(".env.example", 0o644) is None
    assert check(".env", 0o600) is None


def test_effective_mode_respects_closed_directories() -> None:
    closed = _reach(0o700, (True, True))
    assert closed == (False, False)
    assert _effective_mode(0o666, closed) == 0o600
    assert _reach(0o751, (True, True)) == (True, True)
    assert _reach(0o750, (True, True)) == (False, True)


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_file_permissions_in_closed_folder(service: CyberService, tmp_path: Path) -> None:
    folder = tmp_path / "datos"  # fuera del STANLEY_HOME de la prueba
    folder.mkdir()
    folder.chmod(0o700)  # nadie más puede entrar: los bits de «otros» no cuentan
    (folder / ".env").write_text("X=1")
    (folder / ".env").chmod(0o644)
    (folder / "abierto.txt").write_text("x")
    (folder / "abierto.txt").chmod(0o666)
    (folder / "bin").write_text("x")
    (folder / "bin").chmod(0o755 | stat.S_ISUID)
    (folder / "enlace").symlink_to("/etc/passwd")
    auth = authorize(service, [f"path:{folder}"], [P_LOCAL])
    run = service.run_check("file_permissions", f"path:{folder}", auth.id, actor="t")
    assert run["status"] == "completed"
    assert titles(service, run) == ["Archivo con setuid/setgid"]  # no depende del acceso


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_stanley_home_is_private(service: CyberService) -> None:
    home = service.settings.kernel.home
    assert stat.S_IMODE(home.stat().st_mode) == 0o700
    assert stat.S_IMODE(service.settings.db_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(service.settings.kernel.audit_path.stat().st_mode) == 0o600


def test_findings_auto_resolve_when_fixed(service: CyberService, tmp_path: Path) -> None:
    config = tmp_path / "sshd_config"
    config.write_text("PermitRootLogin yes\n", encoding="utf-8")
    auth = authorize(service, [f"path:{config}"], [P_LOCAL])
    first = service.run_check("ssh_config_review", f"path:{config}", auth.id, actor="t")
    config.write_text("PermitRootLogin no\n", encoding="utf-8")
    second = service.run_check("ssh_config_review", f"path:{config}", auth.id, actor="t")
    assert second["findings"] == []
    assert second["resolved"] == first["findings"]
    fixed = service.store.get_finding(first["findings"][0])
    assert fixed is not None
    assert fixed["status"] == "fixed"
    assert fixed["resolved_by_run"] == second["id"]


SSHD = """
# comentario
PermitRootLogin yes
PasswordAuthentication yes
PermitEmptyPasswords yes
X11Forwarding yes
MaxAuthTries 10
PermitRootLogin no   # la segunda aparición no cuenta en OpenSSH
Match User invitado
    PasswordAuthentication no
"""


def test_parse_sshd_first_value_wins() -> None:
    assert parse_sshd(SSHD)["permitrootlogin"] == "yes"


def test_ssh_config_review(service: CyberService, tmp_path: Path) -> None:
    config = tmp_path / "sshd_config"
    config.write_text(SSHD, encoding="utf-8")
    auth = authorize(service, [f"path:{config}"], [P_LOCAL])
    run = service.run_check("ssh_config_review", f"path:{config}", auth.id, actor="t")
    severities = {service.store.get_finding(f)["severity"] for f in run["findings"]}  # type: ignore[index]
    assert len(run["findings"]) == 5
    assert severities == {"critical", "high", "medium", "low"}
    assert any("Match" in limitation for limitation in run["limitations"])


def test_stanley_config_review(
    service: CyberService, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("STANLEY_CORS_ORIGINS", "http://otro-equipo.lan:5173")
    monkeypatch.setenv("STANLEY_RATE_LIMIT_PER_MINUTE", "5000")
    monkeypatch.chdir(tmp_path)
    auth = authorize(service, ["local"], [P_LOCAL])
    run = service.run_check("stanley_config_review", "local", auth.id, actor="t")
    assert titles(service, run) == [
        "CORS permite orígenes remotos sin HTTPS",
        "Límite de peticiones muy alto",
    ]
    assert run["inventory"]["backend"]["auth_required"] is True  # Bloque 12: sesión obligatoria
    assert run["inventory"]["backend"]["bearer_required"] is False
