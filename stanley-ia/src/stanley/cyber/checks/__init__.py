"""Comprobaciones de STANLEY CYBER registradas por defecto.

Solo aparecen aquí comprobaciones IMPLEMENTADAS y probadas. Las herramientas externas (Nmap, ZAP,
Wireshark, OpenVAS, Nikto…) no están instaladas: se inventarían en ``tools.py`` como pendientes.
"""

from __future__ import annotations

from stanley.cyber.checks import config_review, logs, permissions, ports, services, web
from stanley.cyber.checks.base import CheckContext, CheckRegistry, CheckSpec
from stanley.cyber.models import OperationClass
from stanley.cyber.runner import IsolationLevel
from stanley.cyber.targets import TargetKind

P_LOCAL, P_REMOTE, ACTIVE = (
    OperationClass.PASSIVE_LOCAL,
    OperationClass.PASSIVE_REMOTE,
    OperationClass.ACTIVE,
)
READONLY = IsolationLevel.TRUSTED_READONLY


def default_registry() -> CheckRegistry:
    registry = CheckRegistry()
    for spec in (
        CheckSpec(
            "exposed_services",
            "Servicios expuestos",
            "Sockets en escucha del propio equipo y su exposición a la red.",
            3,
            "defense",
            P_LOCAL,
            frozenset({TargetKind.LOCAL}),
            READONLY,
            services.run,
            platforms=frozenset({"linux", "win32"}),
        ),
        CheckSpec(
            "file_permissions",
            "Permisos de archivos",
            "Escribibles por todos, archivos sensibles legibles por otros, setuid/setgid.",
            3,
            "defense",
            P_LOCAL,
            frozenset({TargetKind.PATH}),
            READONLY,
            permissions.run,
            platforms=frozenset({"linux", "darwin"}),
        ),
        CheckSpec(
            "log_analysis",
            "Análisis de registros",
            "Fuerza bruta, accesos sospechosos, ataques web, integridad de la auditoría y picos.",
            3,
            "logs",
            P_LOCAL,
            frozenset({TargetKind.PATH}),
            READONLY,
            logs.run,
            params={
                "format": "auth | web | stanley_audit",
                "threshold": "fallos (5)",
                "window_minutes": "ventana (10)",
                "year": "año para syslog",
                "not_found_threshold": "404 por IP (20)",
            },
        ),
        CheckSpec(
            "ssh_config_review",
            "Revisión de sshd_config",
            "Login de root, contraseñas vacías, protocolo 1, MaxAuthTries…",
            3,
            "config",
            P_LOCAL,
            frozenset({TargetKind.PATH}),
            READONLY,
            config_review.run_ssh,
        ),
        CheckSpec(
            "stanley_config_review",
            "Revisión de la configuración de STANLEY",
            "Exposición del backend, CORS, límites y permisos de .env.",
            3,
            "config",
            P_LOCAL,
            frozenset({TargetKind.LOCAL}),
            READONLY,
            config_review.run_stanley,
        ),
        CheckSpec(
            "web_headers",
            "Cabeceras de seguridad HTTP (pasivo)",
            "Una petición GET: HTTPS, HSTS, cabeceras, cookies, CORS, divulgación de versiones.",
            4,
            "web",
            P_REMOTE,
            frozenset({TargetKind.URL}),
            READONLY,
            web.run,
        ),
        CheckSpec(
            "tcp_ports",
            "Puertos TCP de un host autorizado (ACTIVO)",
            "Conexiones TCP a una lista limitada de puertos; requiere confirmación.",
            4,
            "network",
            ACTIVE,
            frozenset({TargetKind.HOST}),
            READONLY,
            ports.run,
            params={"ports": "lista de puertos (por defecto, los comunes, hasta max_ports)"},
        ),
    ):
        registry.register(spec)
    return registry


__all__ = ["CheckContext", "CheckRegistry", "CheckSpec", "default_registry"]
