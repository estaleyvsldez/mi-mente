"""Revisión de configuraciones (fase 3, defensa, operación pasiva local).

* ``ssh_config_review``: analiza un ``sshd_config`` autorizado (solo lectura).
* ``stanley_config_review``: revisa la configuración efectiva del propio STANLEY (backend + .env).
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

from stanley.cyber.checks.base import CheckContext
from stanley.cyber.models import FindingDraft, Reference, Severity

SSH_RULES: dict[str, tuple[set[str], Severity, str, str, list[Reference]]] = {
    "permitemptypasswords": (
        {"yes"},
        Severity.CRITICAL,
        "SSH permite contraseñas vacías",
        "PermitEmptyPasswords no",
        [Reference("CWE", "CWE-258"), Reference("OWASP", "A07:2021")],
    ),
    "protocol": (
        {"1", "1,2", "2,1"},
        Severity.CRITICAL,
        "SSH acepta el protocolo 1 (obsoleto e inseguro)",
        "Protocol 2 (o elimina la directiva en OpenSSH moderno)",
        [Reference("CWE", "CWE-319"), Reference("OWASP", "A02:2021")],
    ),
    "permitrootlogin": (
        {"yes"},
        Severity.HIGH,
        "SSH permite el login directo de root",
        "PermitRootLogin no (o prohibit-password)",
        [Reference("CWE", "CWE-250"), Reference("ATTACK", "T1021.004")],
    ),
    "passwordauthentication": (
        {"yes"},
        Severity.MEDIUM,
        "SSH acepta autenticación por contraseña",
        "PasswordAuthentication no (usa claves)",
        [Reference("CWE", "CWE-307"), Reference("ATTACK", "T1110")],
    ),
    "x11forwarding": (
        {"yes"},
        Severity.LOW,
        "SSH permite reenvío X11",
        "X11Forwarding no si no se usa",
        [Reference("OWASP", "A05:2021")],
    ),
}


def parse_sshd(text: str) -> dict[str, str]:
    """Primera aparición de cada directiva (así lo interpreta OpenSSH), ignorando bloques Match."""
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        key, _, value = line.partition(" ")
        key = key.lower()
        if key == "match":
            break  # las reglas condicionales no se evalúan en esta fase
        values.setdefault(key, value.strip().lower())
    return values


def run_ssh(ctx: CheckContext) -> None:
    path = Path(ctx.target.value)
    if not path.is_file():
        raise FileNotFoundError(f"No es un archivo: {path}")
    ctx.action("read_file", f"{path} (solo lectura)")
    values = parse_sshd(path.read_text(encoding="utf-8", errors="replace"))
    for key, (bad, severity, title, fix, refs) in SSH_RULES.items():
        if values.get(key) in bad:
            ctx.outcome.findings.append(
                FindingDraft(
                    title=title,
                    severity=severity,
                    category="config",
                    description=f"{key} = {values[key]} en {path.name}.",
                    recommendation=f"Cambia a: {fix}. Después: sshd -t y reinicia el servicio.",
                    evidence={"setting": key, "value": values[key], "path": str(path)},
                    references=refs,
                )
            )
    tries = values.get("maxauthtries")
    if tries is not None and tries.isdigit() and int(tries) > 6:
        ctx.outcome.findings.append(
            FindingDraft(
                title="MaxAuthTries elevado",
                severity=Severity.LOW,
                category="config",
                description=f"MaxAuthTries = {tries}: facilita la fuerza bruta.",
                recommendation="MaxAuthTries 3 o 4.",
                evidence={"setting": "maxauthtries", "value": tries},
                references=[Reference("CWE", "CWE-307")],
            )
        )
    ctx.outcome.inventory["directives"] = len(values)
    ctx.outcome.limitations.append("Los bloques 'Match' y los archivos Include no se evalúan aún.")


def run_stanley(ctx: CheckContext) -> None:
    from stanley.backend.config import BackendSettings, is_loopback

    ctx.action("analyze", "configuración efectiva del backend (variables STANLEY_* y .env)")
    settings = BackendSettings.load()
    public = settings.public_view()
    ctx.outcome.inventory["backend"] = public
    if not is_loopback(settings.host):
        ctx.outcome.findings.append(
            FindingDraft(
                title="El backend de STANLEY escucha fuera de 127.0.0.1",
                severity=Severity.MEDIUM,
                category="config",
                description=f"STANLEY_API_HOST={settings.host}: accesible desde la red.",
                recommendation="Usa 127.0.0.1 salvo que necesites acceso remoto (mejor por VPN).",
                evidence={"setting": "STANLEY_API_HOST"},
                references=[Reference("CWE", "CWE-1327")],
                network_exposed=True,
            )
        )
    insecure = [
        o
        for o in settings.cors_origins
        if o.startswith("http://") and "localhost" not in o and "127.0.0.1" not in o
    ]
    if insecure:
        ctx.outcome.findings.append(
            FindingDraft(
                title="CORS permite orígenes remotos sin HTTPS",
                severity=Severity.MEDIUM,
                category="config",
                description=f"Orígenes: {', '.join(insecure)}.",
                recommendation="Permite solo orígenes https:// o locales.",
                evidence={"setting": "STANLEY_CORS_ORIGINS"},
                references=[Reference("CWE", "CWE-942"), Reference("OWASP", "A05:2021")],
            )
        )
    if settings.rate_limit_per_minute > 1000:
        ctx.outcome.findings.append(
            FindingDraft(
                title="Límite de peticiones muy alto",
                severity=Severity.LOW,
                category="config",
                description=f"{settings.rate_limit_per_minute} peticiones/minuto por cliente.",
                recommendation="Mantén un límite razonable (120 por defecto).",
                evidence={"setting": "STANLEY_RATE_LIMIT_PER_MINUTE"},
                references=[Reference("CWE", "CWE-307")],
            )
        )
    env_file = Path(".env").resolve()
    if env_file.is_file() and os.name != "nt":
        ctx.action("read_file", f"permisos de {env_file} (sin leer su contenido)")
        mode = env_file.stat().st_mode
        if mode & (stat.S_IRGRP | stat.S_IROTH):
            ctx.outcome.findings.append(
                FindingDraft(
                    title=".env de STANLEY legible por otros usuarios",
                    severity=Severity.HIGH,
                    category="config",
                    description=f"{env_file} tiene permisos {oct(stat.S_IMODE(mode))}.",
                    recommendation="chmod 600 .env",
                    evidence={"path": str(env_file), "mode": oct(stat.S_IMODE(mode))},
                    references=[Reference("CWE", "CWE-732")],
                )
            )
