"""Análisis de registros (fase 3, defensa, operación pasiva local).

Formatos (``params.format``):

* ``auth``          sshd/syslog: fuerza bruta, acceso tras fallos, login de root, enumeración.
* ``web``           access log "combined": inyección SQL, XSS, path traversal, rutas sensibles,
                    escáneres conocidos y barridos de 404.
* ``stanley_audit`` auditoría del núcleo de STANLEY: integridad de la cadena y fallos de token.

En todos: detección de picos anómalos de eventos por minuto (media + 3 desviaciones típicas).
Solo se LEE el archivo autorizado; nunca se modifica.
"""

from __future__ import annotations

import contextlib
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import unquote_plus

from stanley.cyber.checks.base import CheckContext
from stanley.cyber.models import FindingDraft, Reference, Severity
from stanley.kernel import AuditLog

Analysis = tuple[list[FindingDraft], dict[str, Any], list[datetime]]

SYSLOG_TS = re.compile(r"^(?P<ts>[A-Z][a-z]{2}\s+\d{1,2} \d{2}:\d{2}:\d{2})\s")
ISO_TS = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s"
)
FAILED = re.compile(
    r"Failed (?:password|publickey) for (?:invalid user )?(?P<user>\S+) "
    r"from (?P<ip>[\da-fA-F.:]+)"
)
ACCEPTED = re.compile(r"Accepted (?P<method>\S+) for (?P<user>\S+) from (?P<ip>[\da-fA-F.:]+)")
INVALID_USER = re.compile(r"Invalid user (?P<user>\S+) from (?P<ip>[\da-fA-F.:]+)")
COMBINED = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<ts>[^\]]+)\] "(?P<method>[A-Z]+) (?P<path>\S+)[^"]*" '
    r'(?P<status>\d{3}) \S+(?: "[^"]*" "(?P<ua>[^"]*)")?'
)
WEB_PATTERNS: dict[str, tuple[re.Pattern[str], Reference, Reference]] = {
    "Inyección SQL": (
        re.compile(
            r"union\s+select|'\s*or\s+'?1'?\s*=\s*'?1|sleep\s*\(|information_schema|"
            r"or\s+1\s*=\s*1",
            re.I,
        ),
        Reference("CWE", "CWE-89"),
        Reference("OWASP", "A03:2021"),
    ),
    "Cross-Site Scripting": (
        re.compile(r"<\s*script|javascript:|onerror\s*=|onload\s*=", re.I),
        Reference("CWE", "CWE-79"),
        Reference("OWASP", "A03:2021"),
    ),
    "Path traversal": (
        re.compile(r"\.\./|\.\.\\|/etc/passwd|win\.ini|boot\.ini", re.I),
        Reference("CWE", "CWE-22"),
        Reference("OWASP", "A01:2021"),
    ),
    "Rutas sensibles": (
        re.compile(r"/\.env\b|/\.git/|wp-login\.php|phpmyadmin|/server-status|/\.aws/", re.I),
        Reference("CWE", "CWE-200"),
        Reference("OWASP", "A05:2021"),
    ),
}
SCANNER_UA = re.compile(r"sqlmap|nikto|nmap|masscan|zgrab|gobuster|dirbuster|wpscan|nuclei", re.I)
BRUTE_REFS = [Reference("ATTACK", "T1110"), Reference("CWE", "CWE-307")]


def _finding(
    title: str,
    severity: Severity,
    category: str,
    description: str,
    fix: str,
    evidence: dict[str, Any],
    refs: list[Reference],
    exposed: bool = False,
) -> FindingDraft:
    return FindingDraft(
        title=title,
        severity=severity,
        category=category,
        description=description,
        recommendation=fix,
        evidence=evidence,
        references=refs,
        network_exposed=exposed,
    )


def _line_time(line: str, year: int) -> datetime | None:
    if (iso := ISO_TS.match(line)) is not None:
        try:
            parsed = datetime.fromisoformat(iso["ts"].replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    if (syslog := SYSLOG_TS.match(line)) is not None:
        text = " ".join(syslog["ts"].split())
        with contextlib.suppress(ValueError):
            return datetime.strptime(f"{year} {text}", "%Y %b %d %H:%M:%S").replace(tzinfo=UTC)
    return None


def _read_lines(ctx: CheckContext) -> list[str]:
    path = Path(ctx.target.value)
    if not path.is_file():
        raise FileNotFoundError(f"No es un archivo: {path}")
    size, limit = path.stat().st_size, ctx.settings.max_log_bytes
    ctx.action("read_file", f"{path} ({size} bytes, solo lectura)")
    with path.open("rb") as handle:
        data = handle.read(limit)
    if size > limit:
        ctx.outcome.limitations.append(f"Archivo de {size} bytes: solo se analizaron {limit}")
    return data.decode("utf-8", errors="replace").splitlines()


# --- picos anómalos -------------------------------------------------------------------------
def spike_findings(times: list[datetime], source: str) -> list[FindingDraft]:
    if not times:
        return []
    per_minute = Counter(t.replace(second=0, microsecond=0) for t in times)
    start, end = min(per_minute), max(per_minute)
    minutes = int((end - start).total_seconds() // 60) + 1
    if minutes < 10:
        return []
    series = [per_minute.get(start + timedelta(minutes=i), 0) for i in range(minutes)]
    mean, stdev = statistics.fmean(series), statistics.pstdev(series)
    threshold = mean + 3 * stdev
    return [
        _finding(
            f"Pico anómalo de actividad en {source}",
            Severity.MEDIUM,
            "logs",
            f"{count} eventos en el minuto {start + timedelta(minutes=i):%Y-%m-%d %H:%M} UTC "
            f"(media {mean:.1f}, umbral {threshold:.1f}).",
            "Revisa qué originó el pico (ataque, error o tarea programada).",
            {
                "minute": (start + timedelta(minutes=i)).isoformat(),
                "count": count,
                "mean": round(mean, 2),
            },
            [Reference("OWASP", "A09:2021")],
        )
        for i, count in enumerate(series)
        if count > threshold and count >= 10
    ]


# --- sshd / syslog --------------------------------------------------------------------------
@dataclass
class AuthEvents:
    failures: dict[str, list[datetime | None]] = field(default_factory=lambda: defaultdict(list))
    invalid_users: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    accepted: list[tuple[datetime | None, str, str, str]] = field(default_factory=list)
    times: list[datetime] = field(default_factory=list)


def parse_auth(lines: list[str], year: int) -> AuthEvents:
    events = AuthEvents()
    for line in lines:
        stamp = _line_time(line, year)
        if (m := FAILED.search(line)) is not None:
            events.failures[m["ip"]].append(stamp)
        elif (m := ACCEPTED.search(line)) is not None:
            events.accepted.append((stamp, m["user"], m["ip"], m["method"]))
        elif (m := INVALID_USER.search(line)) is not None:
            events.invalid_users[m["ip"]].add(m["user"])
        else:
            continue
        if stamp is not None:
            events.times.append(stamp)
    return events


def peak_in_window(stamps: list[datetime | None], window: int) -> int:
    """Máximo de eventos en una ventana deslizante de ``window`` minutos (sin fecha: total)."""
    dated = sorted(s for s in stamps if s is not None)
    if not dated:
        return len(stamps)
    best, left = 0, 0
    for right, stamp in enumerate(dated):
        while stamp - dated[left] > timedelta(minutes=window):
            left += 1
        best = max(best, right - left + 1)
    return best


def _brute_force_findings(events: AuthEvents, threshold: int, window: int) -> list[FindingDraft]:
    findings = []
    for ip, stamps in events.failures.items():
        peak = peak_in_window(stamps, window)
        if peak >= threshold:
            findings.append(
                _finding(
                    f"Fuerza bruta SSH desde {ip}",
                    Severity.HIGH,
                    "logs",
                    f"{peak} fallos en {window} min ({len(stamps)} en total).",
                    "Bloquea la IP (cortafuegos/fail2ban) y usa claves en vez de contraseñas.",
                    {"ip": ip, "failures": len(stamps), "peak_window": peak},
                    [
                        Reference("ATTACK", "T1110.001"),
                        Reference("CWE", "CWE-307"),
                        Reference("OWASP", "A07:2021"),
                    ],
                    exposed=True,
                )
            )
    for ip, users in events.invalid_users.items():
        if len(users) >= threshold:
            findings.append(
                _finding(
                    f"Enumeración de usuarios SSH desde {ip}",
                    Severity.MEDIUM,
                    "logs",
                    f"{len(users)} nombres de usuario inexistentes probados.",
                    "Bloquea la IP y revisa la exposición del puerto 22.",
                    {"ip": ip, "distinct_users": len(users)},
                    BRUTE_REFS,
                    exposed=True,
                )
            )
    return findings


def _login_findings(events: AuthEvents, threshold: int) -> list[FindingDraft]:
    findings = []
    for stamp, user, ip, method in events.accepted:
        before = [
            s for s in events.failures.get(ip, []) if stamp is None or s is None or s <= stamp
        ]
        if len(before) >= threshold:
            findings.append(
                _finding(
                    f"Acceso correcto tras {len(before)} fallos desde {ip}",
                    Severity.CRITICAL,
                    "logs",
                    f"'{user}' entró por {method} tras fuerza bruta desde la misma IP: "
                    "posible cuenta comprometida.",
                    "Incidente: revoca sesiones, cambia credenciales y revisa la actividad.",
                    {"ip": ip, "user": user, "failures_before": len(before)},
                    [Reference("ATTACK", "T1078"), Reference("ATTACK", "T1110")],
                    exposed=True,
                )
            )
        if user == "root":
            findings.append(
                _finding(
                    f"Inicio de sesión de root por SSH desde {ip}",
                    Severity.MEDIUM,
                    "logs",
                    "Se aceptó un acceso directo como root.",
                    "Configura PermitRootLogin no y usa un usuario con sudo.",
                    {"ip": ip, "user": user},
                    [Reference("CWE", "CWE-250"), Reference("ATTACK", "T1021.004")],
                )
            )
    return findings


def analyze_auth(lines: list[str], params: dict[str, Any]) -> Analysis:
    threshold = int(params.get("threshold", 5))
    window = int(params.get("window_minutes", 10))
    events = parse_auth(lines, int(params.get("year", datetime.now(UTC).year)))
    findings = _brute_force_findings(events, threshold, window)
    findings += _login_findings(events, threshold)
    summary = {
        "failed_by_ip": {ip: len(s) for ip, s in events.failures.items()},
        "accepted": len(events.accepted),
    }
    return findings, summary, events.times


# --- access log -----------------------------------------------------------------------------
@dataclass
class WebEvents:
    hits: dict[tuple[str, str], list[tuple[str, str]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    not_found: Counter[str] = field(default_factory=Counter)
    scanners: dict[str, str] = field(default_factory=dict)
    times: list[datetime] = field(default_factory=list)
    parsed: int = 0


def parse_web(lines: list[str]) -> WebEvents:
    events = WebEvents()
    for line in lines:
        m = COMBINED.match(line)
        if m is None:
            continue
        events.parsed += 1
        with contextlib.suppress(ValueError):
            stamp = datetime.strptime(m["ts"], "%d/%b/%Y:%H:%M:%S %z")
            events.times.append(stamp.astimezone(UTC))
        ip, path = m["ip"], unquote_plus(m["path"])
        if m["status"] == "404":
            events.not_found[ip] += 1
        if m["ua"] and SCANNER_UA.search(m["ua"]):
            events.scanners[ip] = m["ua"][:120]
        for name, (pattern, _, _) in WEB_PATTERNS.items():
            if pattern.search(path):
                events.hits[(ip, name)].append((path[:200], m["status"]))
    return events


def analyze_web(lines: list[str], params: dict[str, Any]) -> Analysis:
    threshold = int(params.get("not_found_threshold", 20))
    events = parse_web(lines)
    findings = []
    for (ip, name), samples in events.hits.items():
        ok = [s for s in samples if s[1].startswith("2")]
        _, cwe, owasp = WEB_PATTERNS[name]
        findings.append(
            _finding(
                f"Intentos de {name} desde {ip}",
                Severity.HIGH if ok else Severity.MEDIUM,
                "web",
                f"{len(samples)} peticiones con patrones de {name}; {len(ok)} con respuesta 2xx "
                "(revisar si tuvieron éxito).",
                "Valida y parametriza entradas, usa un WAF y bloquea la IP si persiste.",
                {
                    "ip": ip,
                    "requests": len(samples),
                    "responses_2xx": len(ok),
                    "examples": [p for p, _ in samples[:3]],
                },
                [cwe, owasp, Reference("ATTACK", "T1190")],
                exposed=True,
            )
        )
    for ip, count in events.not_found.items():
        if count >= threshold or ip in events.scanners:
            agent = f"; agente: {events.scanners[ip]}" if ip in events.scanners else ""
            findings.append(
                _finding(
                    f"Escaneo web desde {ip}",
                    Severity.MEDIUM,
                    "web",
                    f"{count} respuestas 404{agent}",
                    "Limita la tasa de peticiones y bloquea escáneres no autorizados.",
                    {"ip": ip, "not_found": count, "scanner": events.scanners.get(ip)},
                    [Reference("ATTACK", "T1595"), Reference("ATTACK", "T1595.002")],
                    exposed=True,
                )
            )
    ips = {ip for ip, _ in events.hits} | set(events.not_found)
    return findings, {"parsed_requests": events.parsed, "ips": len(ips)}, events.times


# --- auditoría de STANLEY -------------------------------------------------------------------
def analyze_stanley_audit(ctx: CheckContext, params: dict[str, Any]) -> Analysis:
    threshold = int(params.get("threshold", 5))
    audit = AuditLog(Path(ctx.target.value))
    ctx.action("read_file", f"{ctx.target.value} (verificación de la cadena SHA-256)")
    result = audit.verify()
    if not result.ok:
        tampered = _finding(
            "Registro de auditoría de STANLEY alterado",
            Severity.CRITICAL,
            "logs",
            f"La cadena se rompe en la línea {result.error_line}: {result.reason}.",
            "Conserva el archivo como evidencia y restaura la copia de seguridad.",
            {"line": result.error_line, "reason": result.reason},
            [Reference("ATTACK", "T1070"), Reference("OWASP", "A09:2021")],
        )
        return [tampered], {"records_valid": result.records, "integrity": False}, []
    failures: Counter[str] = Counter()
    times = []
    for record in audit.records():
        times.append(datetime.fromisoformat(record.ts))
        if record.event == "backend.auth_failed":
            failures[str(record.data.get("client", "?"))] += 1
    findings = [
        _finding(
            f"Intentos repetidos de token contra la API desde {client}",
            Severity.HIGH,
            "logs",
            f"{count} peticiones con token ausente o inválido.",
            "Averigua el origen, rota STANLEY_API_TOKEN y limita la exposición.",
            {"ip": client, "auth_failures": count},
            BRUTE_REFS,
            exposed=True,
        )
        for client, count in failures.items()
        if count >= threshold
    ]
    summary = {"records_valid": result.records, "integrity": True, "auth_failures": dict(failures)}
    return findings, summary, times


def run(ctx: CheckContext) -> None:
    fmt = str(ctx.params.get("format", "")).lower()
    if fmt == "stanley_audit":
        findings, summary, times = analyze_stanley_audit(ctx, ctx.params)
    elif fmt in {"auth", "web"}:
        lines = _read_lines(ctx)
        analyzer = analyze_auth if fmt == "auth" else analyze_web
        findings, summary, times = analyzer(lines, ctx.params)
        summary["lines"] = len(lines)
    else:
        raise ValueError("params.format debe ser 'auth', 'web' o 'stanley_audit'")
    ctx.action("analyze", f"formato {fmt}: {len(findings)} hallazgos, {len(times)} eventos")
    findings += spike_findings(times, Path(ctx.target.value).name)
    ctx.outcome.findings.extend(findings)
    ctx.outcome.inventory.update(summary)
