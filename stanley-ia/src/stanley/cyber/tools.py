"""Inventario REAL de herramientas de seguridad externas (reutiliza ``ToolDiscovery`` del Bloque 3).

``integration`` indica el estado en STANLEY CYBER, independiente de que esté instalada:

* ``pending``      se integrará con un adaptador propio (requiere instalación + sandbox).
* ``limited``      solo se integrarán funciones no ofensivas (p. ej. Metasploit: sin explotación).
* ``helper``       utilidad local de apoyo.
* ``manual``       herramienta gráfica de uso manual (sin CLI estable que automatizar).
"""

from __future__ import annotations

from typing import Any

from stanley.tools import ToolDiscovery, ToolRole, ToolSpec, tool

ANALYZER = {ToolRole.ANALYZER}

SECURITY_TOOLS: tuple[tuple[ToolSpec, str, str], ...] = (
    (tool("nmap", "Nmap", ANALYZER, "nmap"), "pending", "Descubrimiento de puertos y servicios"),
    (
        tool("zap", "OWASP ZAP", ANALYZER, "zap.sh", "zaproxy", "zap", version_args=("-version",)),
        "pending",
        "Escáner de aplicaciones web",
    ),
    (
        tool("burp", "Burp Suite", ANALYZER, "burpsuite", version_args=()),
        "manual",
        "Proxy web (uso manual)",
    ),
    (tool("tshark", "Wireshark (tshark)", ANALYZER, "tshark"), "pending", "Análisis de tráfico"),
    (
        tool("msfconsole", "Metasploit Framework", ANALYZER, "msfconsole"),
        "limited",
        "Solo módulos auxiliares de verificación; la explotación está prohibida",
    ),
    (
        tool("gvm-cli", "Greenbone / OpenVAS", ANALYZER, "gvm-cli"),
        "pending",
        "Escáner de vulnerabilidades",
    ),
    (
        tool("nikto", "Nikto", ANALYZER, "nikto", version_args=("-Version",)),
        "pending",
        "Escáner de servidores web",
    ),
    (tool("yara", "YARA", ANALYZER, "yara"), "pending", "Reglas de malware (Fase 5)"),
    (tool("clamscan", "ClamAV", ANALYZER, "clamscan"), "pending", "Antivirus (Fase 5)"),
    (tool("file", "file", ANALYZER, "file"), "helper", "Identificación de tipos de archivo"),
    (tool("strings", "strings", ANALYZER, "strings"), "helper", "Cadenas en binarios (Fase 5)"),
    (
        tool("lsof", "lsof", ANALYZER, "lsof", version_args=("-v",)),
        "helper",
        "Archivos y sockets abiertos",
    ),
)


def inventory(discovery: ToolDiscovery | None = None) -> list[dict[str, Any]]:
    probe = discovery or ToolDiscovery(timeout=10)
    statuses = probe.probe_all(spec for spec, _, _ in SECURITY_TOOLS)
    rows = []
    for spec, integration, purpose in SECURITY_TOOLS:
        status = statuses[spec.id]
        rows.append(
            {
                "id": spec.id,
                "name": spec.name,
                "purpose": purpose,
                "installed": status.state.value,
                "version": status.version,
                "integration": integration,
            }
        )
    return rows
