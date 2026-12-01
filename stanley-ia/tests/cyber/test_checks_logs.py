from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from stanley.cyber import CyberService
from stanley.cyber.checks.logs import peak_in_window, spike_findings
from stanley.cyber.models import OperationClass
from stanley.kernel import AuditLog
from tests.cyber.conftest import authorize, titles

P_LOCAL = OperationClass.PASSIVE_LOCAL


def _auth_log() -> str:
    lines = [
        f"Nov 30 10:0{i}:00 srv sshd[1]: Failed password for root from 203.0.113.7 port 4{i} ssh2"
        for i in range(6)
    ]
    lines.append(
        "Nov 30 10:07:00 srv sshd[1]: Accepted password for root from 203.0.113.7 port 50 ssh2"
    )
    lines += [
        f"Nov 30 11:00:0{i} srv sshd[2]: Invalid user u{i} from 198.51.100.9 port 1"
        for i in range(5)
    ]
    lines.append("Nov 30 12:00:00 srv sshd[3]: Failed password for ana from 192.0.2.1 port 9 ssh2")
    return "\n".join(lines) + "\n"


def _run(service: CyberService, tmp_path: Path, name: str, content: str, fmt: str) -> dict:  # type: ignore[type-arg]
    log = tmp_path / name
    log.write_text(content, encoding="utf-8")
    auth = authorize(service, [f"path:{tmp_path}"], [P_LOCAL])
    return service.run_check(
        "log_analysis", f"path:{log}", auth.id, actor="t", params={"format": fmt, "year": 2026}
    )


def test_auth_log_analysis(service: CyberService, tmp_path: Path) -> None:
    run = _run(service, tmp_path, "auth.log", _auth_log(), "auth")
    assert run["status"] == "completed", run.get("error")
    assert titles(service, run) == [
        "Acceso correcto tras 6 fallos desde 203.0.113.7",
        "Enumeración de usuarios SSH desde 198.51.100.9",
        "Fuerza bruta SSH desde 203.0.113.7",
        "Inicio de sesión de root por SSH desde 203.0.113.7",
    ]
    critical = [service.store.get_finding(f) for f in run["findings"]]
    assert any(f["severity"] == "critical" for f in critical)  # type: ignore[index]


WEB = (
    "\n".join(
        [
            '203.0.113.50 - - [30/Nov/2026:10:00:00 +0000] "GET /item?id=1%27%20OR%201=1-- HTTP/1.1" 200 5 "-" "sqlmap/1.8"',  # noqa: E501
            '203.0.113.50 - - [30/Nov/2026:10:00:01 +0000] "GET /search?q=%3Cscript%3Ealert(1)%3C/script%3E HTTP/1.1" 400 5 "-" "curl"',  # noqa: E501
            '203.0.113.50 - - [30/Nov/2026:10:00:02 +0000] "GET /../../etc/passwd HTTP/1.1" 404 5 "-" "curl"',  # noqa: E501
            '198.51.100.4 - - [30/Nov/2026:10:00:03 +0000] "GET /.env HTTP/1.1" 404 5 "-" "Moz"',
            '192.0.2.10 - - [30/Nov/2026:10:00:04 +0000] "GET / HTTP/1.1" 200 5 "-" "Mozilla"',
        ]
    )
    + "\n"
)


def test_web_log_analysis(service: CyberService, tmp_path: Path) -> None:
    run = _run(service, tmp_path, "access.log", WEB, "web")
    assert titles(service, run) == [
        "Escaneo web desde 203.0.113.50",
        "Intentos de Cross-Site Scripting desde 203.0.113.50",
        "Intentos de Inyección SQL desde 203.0.113.50",
        "Intentos de Path traversal desde 203.0.113.50",
        "Intentos de Rutas sensibles desde 198.51.100.4",
    ]
    sqli = next(
        service.store.get_finding(f)
        for f in run["findings"]
        if "SQL" in service.store.get_finding(f)["title"]
    )  # type: ignore[index]
    assert sqli["severity"] == "high"  # respuesta 200: posible éxito  # type: ignore[index]
    assert {r["id"] for r in sqli["references"]} >= {"CWE-89", "A03:2021"}  # type: ignore[index]


def test_stanley_audit_tampering_and_token_attempts(service: CyberService, tmp_path: Path) -> None:
    audit_path = tmp_path / "audit.jsonl"
    audit = AuditLog(audit_path)
    for _ in range(6):
        audit.append("backend.auth_failed", "api", {"client": "192.0.2.77", "path": "/x"})
    auth = authorize(service, [f"path:{tmp_path}"], [P_LOCAL])
    params = {"format": "stanley_audit"}
    run = service.run_check("log_analysis", f"path:{audit_path}", auth.id, actor="t", params=params)
    assert titles(service, run) == ["Intentos repetidos de token contra la API desde 192.0.2.77"]
    text = audit_path.read_text(encoding="utf-8").replace("/x", "/y", 1)
    audit_path.write_text(text, encoding="utf-8")
    tampered = service.run_check(
        "log_analysis", f"path:{audit_path}", auth.id, actor="t", params=params
    )
    assert titles(service, tampered) == ["Registro de auditoría de STANLEY alterado"]


def test_spike_detection_and_window() -> None:
    base = datetime(2026, 11, 30, 10, tzinfo=UTC)
    times = [base + timedelta(minutes=m) for m in range(30)]
    times += [base + timedelta(minutes=15, seconds=s) for s in range(40)]
    findings = spike_findings(times, "x.log")
    assert len(findings) == 1
    assert findings[0].evidence["count"] == 41
    stamps = [base + timedelta(minutes=m * 3) for m in range(5)]
    assert peak_in_window(list(stamps), 10) == 4
    assert peak_in_window([None, None], 10) == 2


def test_unknown_log_format_fails_cleanly(service: CyberService, tmp_path: Path) -> None:
    run = _run(service, tmp_path, "x.log", "hola\n", "binario")
    assert run["status"] == "failed"
    assert "params.format" in run["error"]
