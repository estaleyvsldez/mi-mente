from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from stanley.cyber import CyberService
from stanley.cyber.ai import CyberAnalyst, RuleBasedAnalyst
from stanley.cyber.checks.base import CheckRegistry, CheckSpec
from stanley.cyber.models import OperationClass
from stanley.cyber.runner import IsolationLevel
from stanley.cyber.targets import TargetKind
from stanley.cyber.tools import inventory
from stanley.kernel import Settings
from stanley.tools import ToolDiscovery
from tests.cyber.conftest import authorize, titles

INSECURE_HEADERS = {
    "Server": "Apache/2.4.1",
    "X-Powered-By": "PHP/7.0",
    "Set-Cookie": "sesion=abc; Path=/",
    "Content-Type": "text/html",
}
SECURE_HEADERS = {
    "Content-Type": "application/json",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Set-Cookie": "sesion=abc; HttpOnly; Secure; SameSite=Strict",
}


@pytest.fixture
def web_server() -> Iterator[Any]:
    config: dict[str, Any] = {"headers": {}, "reflect_cors": False, "requests": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            config["requests"] += 1
            self.send_response(200)
            for name, value in config["headers"].items():
                self.send_header(name, value)
            if config["reflect_cors"]:
                self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin", ""))
                self.send_header("Access-Control-Allow-Credentials", "true")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args: Any) -> None:
            pass

        def version_string(self) -> str:
            return config["headers"].get("Server", "")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    config["url"] = f"http://127.0.0.1:{server.server_address[1]}/"
    yield config
    server.shutdown()
    server.server_close()


def _web_run(service: CyberService, url: str) -> dict[str, Any]:
    auth = authorize(service, [f"url:{url}"], [OperationClass.PASSIVE_REMOTE])
    return service.run_check("web_headers", f"url:{url}", auth.id, actor="t")


def test_web_headers_insecure_site(service: CyberService, web_server: dict[str, Any]) -> None:
    web_server["headers"] = INSECURE_HEADERS
    web_server["reflect_cors"] = True
    run = _web_run(service, web_server["url"])
    assert run["status"] == "completed", run.get("error")
    found = titles(service, run)
    for expected in (
        "CORS refleja cualquier origen",
        "Cookie 'sesion' sin HttpOnly",
        "Divulgación de tecnología en Server",
        "Divulgación de tecnología en X-Powered-By",
        "Falta Content-Security-Policy",
        "Sin protección frente a clickjacking",
    ):
        assert expected in found
    cors = next(
        service.store.get_finding(f)
        for f in run["findings"]
        if "CORS" in service.store.get_finding(f)["title"]
    )  # type: ignore[index]
    assert cors["severity"] == "high"  # type: ignore[index]
    assert web_server["requests"] == 1  # una sola petición
    assert [a["kind"] for a in run["actions"]].count("http_request") == 1


def test_web_headers_secure_site(service: CyberService, web_server: dict[str, Any]) -> None:
    web_server["headers"] = SECURE_HEADERS
    run = _web_run(service, web_server["url"])
    assert titles(service, run) == []


def test_web_target_out_of_scope(service: CyberService, web_server: dict[str, Any]) -> None:
    auth = authorize(service, [f"url:{web_server['url']}api/"], [OperationClass.PASSIVE_REMOTE])
    run = service.run_check("web_headers", f"url:{web_server['url']}admin", auth.id, actor="t")
    assert run["status"] == "denied"
    assert web_server["requests"] == 0  # no se envió nada


def test_port_limit_enforced(service: CyberService) -> None:
    auth = authorize(service, ["host:127.0.0.1"], [OperationClass.ACTIVE], max_ports=2)
    params = {"ports": [1, 2, 3]}
    first = service.run_check("tcp_ports", "host:127.0.0.1", auth.id, actor="t", params=params)
    service.confirm(first["confirmation"]["id"], "tester")
    run = service.run_check(
        "tcp_ports",
        "host:127.0.0.1",
        auth.id,
        actor="t",
        params=params,
        confirmation_id=first["confirmation"]["id"],
    )
    assert run["status"] == "failed"
    assert "como máximo 2 puertos" in run["error"]
    assert not [a for a in run["actions"] if a["kind"] == "tcp_connect"]


def test_service_rejects_unknown_and_wrong_target(service: CyberService) -> None:
    auth = authorize(service, ["local"], [OperationClass.PASSIVE_LOCAL])
    assert (
        "desconocida"
        in service.run_check("denial_of_service", "local", auth.id, actor="t")["error"]
    )
    assert (
        "solo admite" in service.run_check("file_permissions", "local", auth.id, actor="t")["error"]
    )


def test_isolation_unavailable_blocks_tool(tmp_path: Path) -> None:
    registry = CheckRegistry()
    registry.register(
        CheckSpec(
            "dynamic_sample",
            "Análisis dinámico",
            "requiere VM",
            5,
            "malware",
            OperationClass.PASSIVE_LOCAL,
            frozenset({TargetKind.LOCAL}),
            IsolationLevel.VIRTUAL_MACHINE,
            lambda ctx: None,
        )
    )
    svc = CyberService.open(Settings(home=tmp_path / "h"), registry=registry)
    auth = authorize(svc, ["local"], [OperationClass.PASSIVE_LOCAL])
    run = svc.run_check("dynamic_sample", "local", auth.id, actor="t")
    svc.close()
    assert run["status"] == "unsupported"
    assert "virtual_machine" in run["error"]


def test_registry_refuses_forbidden_and_intrusive() -> None:
    registry = CheckRegistry()
    for check_id, operation in (
        ("credential_attack_ssh", OperationClass.PASSIVE_LOCAL),
        ("verify_cve", OperationClass.INTRUSIVE),
    ):
        with pytest.raises(ValueError):  # noqa: PT011
            registry.register(
                CheckSpec(
                    check_id,
                    "x",
                    "x",
                    4,
                    "x",
                    operation,
                    frozenset({TargetKind.LOCAL}),
                    IsolationLevel.TRUSTED_READONLY,
                    lambda ctx: None,
                )
            )


def test_findings_dedupe_status_and_report(service: CyberService, tmp_path: Path) -> None:
    config = tmp_path / "sshd_config"
    config.write_text("PermitRootLogin yes\n", encoding="utf-8")
    auth = authorize(service, [f"path:{config}"], [OperationClass.PASSIVE_LOCAL])
    first = service.run_check("ssh_config_review", f"path:{config}", auth.id, actor="t")
    second = service.run_check("ssh_config_review", f"path:{config}", auth.id, actor="t")
    assert first["findings"] == second["findings"]
    finding = service.store.get_finding(first["findings"][0])
    assert finding is not None
    assert finding["occurrences"] == 2
    assert finding["references"][0]["title"]  # enriquecido desde la base de conocimientos
    service.set_finding_status(finding["id"], "accepted", "t")
    assert service.status()["posture"]["open_findings"] == 0
    report = service.report(first["id"])
    assert report["runs"][0]["id"] == first["id"]
    assert "# Informe de seguridad" in report["markdown"]
    assert "Ejecuté" in report["markdown"]


def test_correlation_across_sources(service: CyberService, tmp_path: Path) -> None:
    auth_log = tmp_path / "auth.log"
    auth_log.write_text(
        "".join(
            f"Nov 30 10:0{i}:00 s sshd[1]: Failed password for x from 203.0.113.9 port 1 ssh2\n"
            for i in range(6)
        ),
        encoding="utf-8",
    )
    web_log = tmp_path / "access.log"
    web_log.write_text(
        '203.0.113.9 - - [30/Nov/2026:10:00:00 +0000] "GET /.git/config '
        'HTTP/1.1" 404 1 "-" "nikto"\n',
        encoding="utf-8",
    )
    auth = authorize(service, [f"path:{tmp_path}"], [OperationClass.PASSIVE_LOCAL])
    service.run_check(
        "log_analysis", f"path:{auth_log}", auth.id, actor="t", params={"format": "auth"}
    )
    service.run_check(
        "log_analysis", f"path:{web_log}", auth.id, actor="t", params={"format": "web"}
    )
    correlations = service.status()["correlations"]
    assert [c["ip"] for c in correlations] == ["203.0.113.9"]


def test_analyst_is_read_only_and_not_ai(service: CyberService) -> None:
    analyst = RuleBasedAnalyst()
    assert isinstance(analyst, CyberAnalyst)
    findings = [
        {
            "id": "f1",
            "title": "X",
            "severity": "high",
            "risk": 7.5,
            "status": "open",
            "recommendation": "Arregla X",
            "check_id": "c",
            "category": "c",
            "evidence": {},
        }
    ]
    note = analyst.explain(findings)
    assert "sin IA" in note.generated_by
    assert note.recommendations == ["Arregla X"]
    assert findings[0]["status"] == "open"  # no modifica la entrada
    assert not hasattr(analyst, "run_check")


def test_knowledge_base(service: CyberService) -> None:
    owasp = service.kb.search(entry_type="owasp")
    assert len(owasp) == 10
    assert all(not e["verified"] and e["source"]["url"].startswith("https://") for e in owasp)
    assert service.kb.get("cwe", "CWE-89")["title"].endswith("('SQL Injection')")  # type: ignore[index]
    assert [e["id"] for e in service.kb.search(query="brute force")] == ["T1110", "T1110.001"]
    nvd = {
        "vulnerabilities": [
            {
                "cve": {
                    "id": "CVE-2099-0001",
                    "published": "2099-01-01T00:00:00",
                    "descriptions": [
                        {"lang": "es", "value": "x"},
                        {"lang": "en", "value": "Test entry"},
                    ],
                    "weaknesses": [{"description": [{"lang": "en", "value": "CWE-79"}]}],
                }
            }
        ]
    }
    assert service.kb.import_nvd_json(nvd) == 1
    cve = service.kb.get("cve", "CVE-2099-0001")
    assert cve is not None
    assert cve["data"]["cwe"] == ["CWE-79"]
    assert cve["verified"] is True
    with pytest.raises(ValueError, match="fuente"):
        service.kb.upsert({"type": "cwe", "id": "CWE-1"})
    assert service.kb.seed() == 0  # no duplica ni pisa entradas existentes


def test_tools_inventory_reports_reality(tmp_path: Path) -> None:
    rows = inventory(ToolDiscovery(search_path=str(tmp_path)))  # PATH vacío
    assert {r["installed"] for r in rows} == {"missing"}
    by_id = {r["id"]: r for r in rows}
    assert by_id["msfconsole"]["integration"] == "limited"
    assert by_id["nmap"]["integration"] == "pending"
