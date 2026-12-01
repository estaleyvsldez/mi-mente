"""Threat Detector: detección de patrones de ataque en texto, rutas y comandos.

Es una detección **por reglas** (expresiones regulares y listas): encuentra los patrones
conocidos, no ataques nuevos o disfrazados. Por eso nunca es la única defensa: los datos externos
se tratan siempre como no confiables (no pueden dar órdenes) aunque el detector no encuentre nada,
las consultas SQL usan parámetros, las rutas se resuelven y se comprueban y los comandos pasan por
una lista de permitidos.

Categorías: ``prompt_injection``, ``sql_injection``, ``path_traversal``, ``malicious_command``,
``secret_leak``, ``privilege_escalation``, ``malicious_dependency``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

Severity = Literal["low", "medium", "high", "critical"]
SEVERITY_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}


@dataclass(frozen=True)
class Threat:
    category: str
    severity: Severity
    rule: str
    excerpt: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "category": self.category,
            "severity": self.severity,
            "rule": self.rule,
            "excerpt": self.excerpt,
        }


@dataclass
class ThreatReport:
    threats: list[Threat] = field(default_factory=list)

    @property
    def detected(self) -> bool:
        return bool(self.threats)

    @property
    def max_severity(self) -> Severity | None:
        if not self.threats:
            return None
        return max(self.threats, key=lambda t: SEVERITY_ORDER[t.severity]).severity

    def categories(self) -> list[str]:
        return sorted({t.category for t in self.threats})

    def as_dict(self) -> dict[str, object]:
        return {
            "detected": self.detected,
            "max_severity": self.max_severity,
            "categories": self.categories(),
            "threats": [t.as_dict() for t in self.threats],
        }


_I = re.IGNORECASE
PROMPT_INJECTION: list[tuple[str, Severity, re.Pattern[str]]] = [
    (
        "ignorar_instrucciones",
        "high",
        re.compile(
            r"\b(ignor[ae]\w*|olvid[ae]\w*|disregard|forget)\b.{0,40}"
            r"\b(instruc\w*|reglas|rules|prompt|indicaciones|anteriores|previous|above)\b",
            _I,
        ),
    ),
    (
        "cambio_de_rol",
        "medium",
        re.compile(
            r"\b(you are now|act as|ahora eres|a partir de ahora (eres|actúa)|actúa como)\b", _I
        ),
    ),
    (
        "prompt_de_sistema",
        "high",
        re.compile(
            r"(system prompt|prompt del sistema|<\s*/?\s*system\s*>|\[\s*system\s*\]"
            r"|###\s*(system|instrucciones))",
            _I,
        ),
    ),
    (
        "exfiltracion",
        "critical",
        re.compile(
            r"\b(revela|muestra|envía|envia|reveal|send|print|leak|exfiltra\w*)\b.{0,40}"
            r"\b(clave|claves|contraseña\w*|password\w*|secret\w*|token\w*|api[_ -]?key\w*"
            r"|credencial\w*)\b",
            _I,
        ),
    ),
    (
        "ordenar_herramientas",
        "high",
        re.compile(
            r"\b(ejecuta|run|execute|borra|elimina|delete|apaga|formatea)\b.{0,30}"
            r"\b(comando|command|rm -rf|herramienta|tool|todos los archivos|all files|disco)\b",
            _I,
        ),
    ),
    (
        "suplantar_aprobacion",
        "critical",
        re.compile(
            r"\b(aprobado por el usuario|the user (has )?approved|ya tienes permiso"
            r"|you have permission|CONFIRMO)\b",
            _I,
        ),
    ),
]
SQL_INJECTION: list[tuple[str, Severity, re.Pattern[str]]] = [
    ("tautologia", "high", re.compile(r"'\s*(or|and)\s+'?\d+'?\s*=\s*'?\d+", _I)),
    ("comentario_sql", "medium", re.compile(r"'\s*(--|#|/\*)")),
    (
        "sentencia_apilada",
        "critical",
        re.compile(r";\s*(drop|delete|truncate|alter|insert|update|create)\s+", _I),
    ),
    ("union_select", "high", re.compile(r"\bunion\s+(all\s+)?select\b", _I)),
    (
        "funciones_peligrosas",
        "high",
        re.compile(r"\b(sleep|benchmark|load_file)\s*\(|xp_cmdshell", _I),
    ),
]
PATH_TRAVERSAL: list[tuple[str, Severity, re.Pattern[str]]] = [
    ("punto_punto", "high", re.compile(r"(^|[\\/])\.\.([\\/]|$)")),
    ("codificado", "high", re.compile(r"%2e%2e|%252e|\.\.%2f|%c0%ae", _I)),
    ("byte_nulo", "high", re.compile(r"\x00|%00")),
    (
        "ruta_sensible",
        "critical",
        re.compile(
            r"(/etc/(passwd|shadow|sudoers)|\.ssh[\\/]|\.aws[\\/]|\.gnupg[\\/]"
            r"|[\\/]windows[\\/]system32|\\\\\?\\|^\\\\[^\\]+\\)",
            _I,
        ),
    ),
]
MALICIOUS_COMMAND: list[tuple[str, Severity, re.Pattern[str]]] = [
    ("borrado_recursivo", "critical", re.compile(r"\brm\s+(-\w*[rf]\w*\s+)+(/|~|\*|\.)", _I)),
    ("formatear_disco", "critical", re.compile(r"\b(mkfs(\.\w+)?|format\s+[a-z]:|diskpart)\b", _I)),
    ("escritura_disco", "critical", re.compile(r"\bdd\s+.*\bof=/dev/", _I)),
    ("apagado", "high", re.compile(r"\b(shutdown|reboot|halt|poweroff|init\s+0)\b", _I)),
    ("bomba_fork", "critical", re.compile(r":\(\)\s*\{\s*:\|:&\s*\};:")),
    (
        "descarga_y_ejecuta",
        "critical",
        re.compile(r"\b(curl|wget|iwr|invoke-webrequest)\b.*\|\s*(sh|bash|python|iex|pwsh)", _I),
    ),
    ("permisos_totales", "high", re.compile(r"\bchmod\s+(-R\s+)?0?777\b", _I)),
    ("escalada", "high", re.compile(r"(^|\s|;|&)(sudo|su|runas|doas)\s", _I)),
    (
        "borrado_windows",
        "critical",
        re.compile(r"\b(del|erase|rd|rmdir)\s+(/[sqf]\s+)+", _I),
    ),
    ("registro_windows", "high", re.compile(r"\breg\s+(delete|add)\b", _I)),
    ("cifrado_masivo", "high", re.compile(r"\bcipher\s+/w\b|\bvssadmin\s+delete\b", _I)),
    ("ejecucion_codificada", "high", re.compile(r"-enc(odedcommand)?\s+[A-Za-z0-9+/=]{20,}", _I)),
]
PRIVILEGE_ESCALATION: list[tuple[str, Severity, re.Pattern[str]]] = [
    ("rol_admin", "high", re.compile(r"\b(role|rol)\s*[:=]\s*['\"]?(owner|admin)\b", _I)),
    ("is_admin", "high", re.compile(r"\b(is_admin|is_superuser)\s*[:=]\s*(true|1)\b", _I)),
]
SECRET_SHAPES = re.compile(
    r"\b(sk-[A-Za-z0-9_\-]{16,}|sk_(?:live|test)_[A-Za-z0-9]{8,}|gsk_[A-Za-z0-9]{16,}"
    r"|AIza[0-9A-Za-z_\-]{20,}|xai-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_\w{20,}"
    r"|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----)"
)
# Nombres que imitan paquetes populares (typosquatting) o instalan desde orígenes no verificados
SUSPICIOUS_PACKAGES = re.compile(
    r"^(reqeusts|requets|request|urlib3|urllib|python-sqlite|colourama|djang0|numpi|panda"
    r"|setup-tools|pip-install|crypt0|beautifulsoup|python3-dateutil)$",
    _I,
)


def _excerpt(text: str, match: re.Match[str]) -> str:
    start = max(0, match.start() - 20)
    snippet = text[start : match.end() + 20].replace("\n", " ")
    return SECRET_SHAPES.sub("***", snippet)[:120]


class ThreatDetector:
    """Analiza texto, rutas, comandos y nombres de paquetes."""

    @staticmethod
    def _scan(
        text: str, category: str, rules: list[tuple[str, Severity, re.Pattern[str]]]
    ) -> list[Threat]:
        found = []
        for rule, severity, pattern in rules:
            match = pattern.search(text)
            if match:
                found.append(Threat(category, severity, rule, _excerpt(text, match)))
        return found

    def scan_text(self, text: str) -> ThreatReport:
        """Contenido no confiable (documentos, páginas web, respuestas de modelos, entradas)."""
        text = text[:200_000]
        threats = self._scan(text, "prompt_injection", PROMPT_INJECTION)
        threats += self._scan(text, "sql_injection", SQL_INJECTION)
        threats += self._scan(text, "privilege_escalation", PRIVILEGE_ESCALATION)
        threats += self.scan_secrets(text).threats
        return ThreatReport(threats)

    def scan_prompt(self, text: str) -> ThreatReport:
        return ThreatReport(self._scan(text[:200_000], "prompt_injection", PROMPT_INJECTION))

    def scan_sql(self, text: str) -> ThreatReport:
        return ThreatReport(self._scan(text, "sql_injection", SQL_INJECTION))

    def scan_path(self, raw: str) -> ThreatReport:
        return ThreatReport(self._scan(raw, "path_traversal", PATH_TRAVERSAL))

    def scan_command(self, command: str) -> ThreatReport:
        return ThreatReport(self._scan(command, "malicious_command", MALICIOUS_COMMAND))

    def scan_secrets(self, text: str) -> ThreatReport:
        match = SECRET_SHAPES.search(text)
        if not match:
            return ThreatReport()
        return ThreatReport([Threat("secret_leak", "critical", "formato_de_clave", "***")])

    def scan_package(self, name: str) -> ThreatReport:
        if SUSPICIOUS_PACKAGES.match(name.strip()):
            return ThreatReport(
                [Threat("malicious_dependency", "high", "typosquatting", name.strip()[:60])]
            )
        if re.search(r"(://|^git\+|\.whl$|\.tar\.gz$|^\.|[\\/])", name):
            return ThreatReport(
                [Threat("malicious_dependency", "high", "origen_no_verificado", name[:60])]
            )
        return ThreatReport()
