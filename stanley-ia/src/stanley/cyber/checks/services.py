"""Servicios expuestos del propio equipo (fase 3, defensa, operación pasiva local).

* Linux: lee ``/proc/net/{tcp,tcp6,udp,udp6}`` (sin ejecutar nada).
* Windows: ``netstat -ano`` mediante el ejecutor seguro (lista blanca). La escucha se detecta por la
  dirección remota (``0.0.0.0:0`` / ``[::]:0``), no por la palabra ``LISTENING``, que Windows
  traduce según el idioma del sistema.
* Otros sistemas: no soportado (se informa, no se inventa).
"""

from __future__ import annotations

import ipaddress
import socket
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from stanley.cyber.checks.base import CheckContext
from stanley.cyber.checks.common import REF_EXPOSED, REF_MISCONFIG, RISKY_PORTS
from stanley.cyber.models import FindingDraft, Severity
from stanley.cyber.runner import SafeCommandRunner

PROC_FILES = {"tcp": "tcp", "tcp6": "tcp", "udp": "udp", "udp6": "udp"}
TCP_LISTEN = "0A"
UDP_UNCONNECTED = "07"


@dataclass(frozen=True)
class Listener:
    proto: str
    address: str
    port: int
    pid: int | None = None

    @property
    def exposure(self) -> str:
        ip = ipaddress.ip_address(self.address)
        if ip.is_loopback:
            return "loopback"
        if ip.is_unspecified:
            return "all_interfaces"
        return "interface"


def _hex_to_ip(hex_addr: str) -> str:
    raw = bytes.fromhex(hex_addr)
    if len(raw) == 4:
        return socket.inet_ntop(socket.AF_INET, struct.pack("<I", struct.unpack(">I", raw)[0]))
    words = [struct.pack("<I", struct.unpack(">I", raw[i : i + 4])[0]) for i in range(0, 16, 4)]
    return str(ipaddress.ip_address(b"".join(words)))


def parse_proc_net(text: str, proto: str) -> list[Listener]:
    listeners = []
    wanted = TCP_LISTEN if proto == "tcp" else UDP_UNCONNECTED
    for line in text.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 4 or fields[3] != wanted:
            continue
        address_hex, port_hex = fields[1].split(":")
        listeners.append(Listener(proto, _hex_to_ip(address_hex), int(port_hex, 16)))
    return listeners


def _split_endpoint(endpoint: str) -> tuple[str, int]:
    host, _, port = endpoint.rpartition(":")
    return host.strip("[]").split("%")[0], int(port)


def parse_netstat(text: str) -> list[Listener]:
    listeners = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 4 or fields[0].upper() not in {"TCP", "UDP"}:
            continue
        proto = fields[0].lower()
        try:
            address, port = _split_endpoint(fields[1])
            ipaddress.ip_address(address)
        except ValueError:
            continue
        remote = fields[2]
        if proto == "tcp" and remote not in {"0.0.0.0:0", "[::]:0"}:
            continue  # conexión establecida, no escucha
        pid = int(fields[-1]) if fields[-1].isdigit() else None
        listeners.append(Listener(proto, address, port, pid))
    return listeners


def _collect_linux(ctx: CheckContext) -> list[Listener]:
    listeners: list[Listener] = []
    for name, proto in PROC_FILES.items():
        path = Path("/proc/net") / name
        if not path.exists():
            continue
        ctx.action("read_file", str(path))
        listeners += parse_proc_net(path.read_text(encoding="ascii"), proto)
    return listeners


def _collect_windows(ctx: CheckContext) -> list[Listener]:
    runner = SafeCommandRunner(ctx.settings.command_timeout_seconds, ctx.action)
    result = runner.run("netstat", ("-ano",))
    if result.returncode != 0:
        raise RuntimeError(f"netstat devolvió {result.returncode}")
    return parse_netstat(result.stdout)


def _finding(listener: Listener) -> FindingDraft:
    risky = RISKY_PORTS.get(listener.port)
    where = "todas las interfaces" if listener.exposure == "all_interfaces" else listener.address
    if risky:
        service, severity = risky
        title = f"{service} expuesto en {listener.proto.upper()}/{listener.port}"
        recommendation = (
            "Si no es imprescindible, desactívalo o haz que escuche solo en 127.0.0.1; si lo es, "
            "restríngelo con el cortafuegos y autenticación fuerte."
        )
    else:
        severity = Severity.LOW
        title = f"Servicio accesible desde la red en {listener.proto.upper()}/{listener.port}"
        recommendation = "Comprueba que este servicio debe ser accesible desde otros equipos."
    return FindingDraft(
        title=title,
        severity=severity,
        category="defense",
        description=f"El puerto {listener.port}/{listener.proto} escucha en {where}.",
        recommendation=recommendation,
        evidence={
            "port": listener.port,
            "proto": listener.proto,
            "address": listener.address,
            "pid": listener.pid,
        },
        references=[*REF_EXPOSED, REF_MISCONFIG],
        network_exposed=True,
    )


def run(ctx: CheckContext) -> None:
    if sys.platform.startswith("linux"):
        listeners = _collect_linux(ctx)
    elif sys.platform == "win32":
        listeners = _collect_windows(ctx)
    else:
        ctx.outcome.supported = False
        ctx.outcome.limitations.append(f"Plataforma {sys.platform} no soportada todavía")
        return
    unique = sorted(set(listeners), key=lambda item: (item.proto, item.port, item.address))
    ctx.action("analyze", f"{len(unique)} sockets en escucha clasificados por exposición")
    ctx.outcome.inventory["listeners"] = [
        {
            "proto": item.proto,
            "address": item.address,
            "port": item.port,
            "pid": item.pid,
            "exposure": item.exposure,
        }
        for item in unique
    ]
    seen: set[tuple[str, int]] = set()
    for item in unique:
        if item.exposure == "loopback" or (item.proto, item.port) in seen:
            continue
        seen.add((item.proto, item.port))
        ctx.outcome.findings.append(_finding(item))
    if sys.platform.startswith("linux"):
        ctx.outcome.limitations.append(
            "Linux: /proc/net no indica el proceso propietario sin privilegios (pid no disponible)."
        )
