"""Priorización de riesgos y correlación de hallazgos (deterministas, sin IA).

* Riesgo (0–10) = peso de la severidad × factor de exposición (1,0 si es accesible desde la red,
  0,8 si es local). Se ordena por riesgo y severidad.
* Correlación: una misma IP que aparece en hallazgos de comprobaciones o dominios distintos
  (p. ej. fuerza bruta SSH + escaneo web) se señala como actividad hostil correlacionada.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from stanley.cyber.models import Severity

WEIGHTS = {
    Severity.INFO: 0.0,
    Severity.LOW: 2.5,
    Severity.MEDIUM: 5.0,
    Severity.HIGH: 7.5,
    Severity.CRITICAL: 10.0,
}


def risk_score(severity: Severity, network_exposed: bool) -> float:
    return round(WEIGHTS[severity] * (1.0 if network_exposed else 0.8), 1)


def prioritize(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(findings, key=lambda f: (-f["risk"], -Severity.parse(f["severity"]), f["title"]))


def posture(findings: list[dict[str, Any]]) -> dict[str, Any]:
    open_findings = [f for f in findings if f["status"] == "open"]
    counts = {s.label: 0 for s in Severity}
    for finding in open_findings:
        counts[finding["severity"]] += 1
    worst = max((Severity.parse(f["severity"]) for f in open_findings), default=Severity.INFO)
    return {
        "open_findings": len(open_findings),
        "by_severity": counts,
        "risk_level": worst.label if open_findings else "none",
        "max_risk_score": max((f["risk"] for f in open_findings), default=0.0),
    }


def correlate(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_ip: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for finding in findings:
        ip = finding.get("evidence", {}).get("ip")
        if ip and finding["status"] == "open":
            by_ip[str(ip)].append(finding)
    correlations = []
    for ip, related in sorted(by_ip.items()):
        sources = {f["check_id"] for f in related} | {f["category"] for f in related}
        if len({f["check_id"] for f in related}) >= 2 or len({f["category"] for f in related}) >= 2:
            correlations.append(
                {
                    "ip": ip,
                    "severity": Severity.HIGH.label,
                    "title": f"Actividad hostil correlacionada desde {ip}",
                    "sources": sorted(sources),
                    "finding_ids": [f["id"] for f in related],
                }
            )
    return correlations
