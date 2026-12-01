"""Datos compartidos: puertos de riesgo y utilidades."""

from __future__ import annotations

from stanley.cyber.models import Reference, Severity

#: Puertos cuyo servicio NO debería estar expuesto a la red sin una razón justificada.
RISKY_PORTS: dict[int, tuple[str, Severity]] = {
    21: ("FTP (credenciales en claro)", Severity.HIGH),
    23: ("Telnet (credenciales en claro)", Severity.HIGH),
    135: ("RPC de Windows", Severity.MEDIUM),
    139: ("NetBIOS / SMB", Severity.HIGH),
    445: ("SMB", Severity.HIGH),
    1433: ("Microsoft SQL Server", Severity.HIGH),
    2375: ("API de Docker sin TLS (control total del host)", Severity.CRITICAL),
    3306: ("MySQL/MariaDB", Severity.HIGH),
    3389: ("Escritorio remoto (RDP)", Severity.HIGH),
    5432: ("PostgreSQL", Severity.HIGH),
    5900: ("VNC", Severity.HIGH),
    6379: ("Redis", Severity.HIGH),
    9200: ("Elasticsearch", Severity.HIGH),
    11211: ("Memcached", Severity.HIGH),
    27017: ("MongoDB", Severity.HIGH),
}
COMMON_PORTS: tuple[int, ...] = (
    21,
    22,
    23,
    25,
    53,
    80,
    110,
    135,
    139,
    143,
    443,
    445,
    1433,
    2375,
    3306,
    3389,
    5432,
    5900,
    6379,
    8000,
    8080,
    8443,
    8765,
    9200,
    27017,
)
REF_EXPOSED = [Reference("CWE", "CWE-1327"), Reference("ATTACK", "T1046")]
REF_MISCONFIG = Reference("OWASP", "A05:2021")
