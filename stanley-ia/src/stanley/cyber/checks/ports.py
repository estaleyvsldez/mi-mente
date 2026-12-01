"""Comprobación de puertos TCP de un host autorizado (fase 4, red, operación ACTIVA).

Conexión TCP completa (connect) a una lista limitada de puertos, de una en una, con tiempo límite y
pausa entre intentos. No envía datos, no identifica versiones ni explota nada. Requiere una
autorización que incluya ``active`` y una confirmación humana para cada ejecución.

No es Nmap: Nmap (no instalado) se integrará con un adaptador propio cuando exista el sandbox.
"""

from __future__ import annotations

import socket
import time

from stanley.cyber.checks.base import CheckContext
from stanley.cyber.checks.common import COMMON_PORTS, REF_EXPOSED, RISKY_PORTS
from stanley.cyber.models import FindingDraft, Severity
from stanley.cyber.targets import resolve

PAUSE_SECONDS = 0.05


def _ports(ctx: CheckContext) -> list[int]:
    raw = ctx.params.get("ports")
    ports = list(COMMON_PORTS) if raw is None else [int(p) for p in raw]
    if any(not 1 <= p <= 65535 for p in ports):
        raise ValueError("Puertos fuera de rango")
    limit = ctx.authorization.max_ports
    if len(ports) > limit:
        if raw is not None:
            raise ValueError(f"La autorización permite como máximo {limit} puertos")
        ports = ports[:limit]
    return sorted(set(ports))


def probe(address: str, port: int, timeout: float) -> bool:
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((address, port)) == 0


def run(ctx: CheckContext) -> None:
    host = ctx.target.value
    addresses = resolve(host)
    address = str(next((a for a in addresses if a.version == 4), addresses[0]))
    ports = _ports(ctx)
    ctx.action("analyze", f"{host} → {address}; {len(ports)} puertos; pausa {PAUSE_SECONDS}s")
    open_ports = []
    for port in ports:
        ctx.action("tcp_connect", f"{address}:{port}")
        if probe(address, port, ctx.settings.tcp_timeout_seconds):
            open_ports.append(port)
        time.sleep(PAUSE_SECONDS)
    ctx.outcome.inventory.update({"address": address, "scanned": ports, "open": open_ports})
    loopback = addresses[0].is_loopback
    if loopback:
        ctx.outcome.limitations.append(
            "Objetivo local (loopback): se inventaría, sin hallazgos de exposición."
        )
        return
    for port in open_ports:
        service, severity = RISKY_PORTS.get(port, (f"Puerto {port}", Severity.LOW))
        ctx.outcome.findings.append(
            FindingDraft(
                title=f"{service} abierto en {host}:{port}",
                severity=severity,
                category="network",
                description=f"El puerto TCP {port} acepta conexiones desde este equipo.",
                recommendation="Cierra o filtra el puerto si no debe ser accesible desde la red.",
                evidence={"ip": address, "port": port},
                references=REF_EXPOSED,
                network_exposed=True,
            )
        )
