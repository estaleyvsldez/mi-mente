"""Input Validator y Output Validator.

**Entradas** (todo lo que llega de una persona, un modelo, un documento o una página web):

* :meth:`InputValidator.safe_path`: resuelve la ruta (enlaces simbólicos incluidos) y exige que
  quede dentro de las raíces autorizadas. Rechaza ``..`` que escape, bytes nulos, rutas UNC,
  nombres de dispositivo de Windows (``CON``, ``NUL``…), flujos alternativos (``archivo:flujo``),
  credenciales (``.ssh``, ``.env``…) y los datos internos de STANLEY.
* :meth:`InputValidator.check_text`: analiza texto no confiable con el Threat Detector. **Nunca**
  convierte el texto en instrucciones: solo informa.

**Salidas** (respuestas de la API, de modelos y de herramientas):

* :meth:`OutputValidator.clean`: oculta secretos.
* :meth:`OutputValidator.untrusted`: envuelve el texto de un modelo, documento o página con su
  análisis de amenazas, para que quien lo use sepa que es **información, no órdenes**.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path, PureWindowsPath
from typing import Any

from stanley.security.secrets import SecretsManager
from stanley.security.threats import ThreatDetector, ThreatReport

DENY_PARTS = frozenset(
    {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".git-credentials", ".password-store"}
)
DENY_NAMES = frozenset(
    {
        ".env",
        ".env.local",
        "shadow",
        "sudoers",
        "id_rsa",
        "id_ecdsa",
        "id_ed25519",
        "credentials.json",
        ".netrc",
        ".pgpass",
        "known_hosts",
    }
)
WINDOWS_DEVICES = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.IGNORECASE)
MAX_PATH_LEN = 1000


class InputRejected(ValueError):
    """Entrada rechazada por seguridad. ``category`` indica el tipo de amenaza."""

    def __init__(self, message: str, *, category: str = "invalid_input") -> None:
        super().__init__(message)
        self.category = category


def _traversal(message: str) -> InputRejected:
    return InputRejected(message, category="path_traversal")


class InputValidator:
    def __init__(self, detector: ThreatDetector | None = None) -> None:
        self.detector = detector or ThreatDetector()

    @staticmethod
    def _check_raw(raw: str) -> None:
        if not raw or len(raw) > MAX_PATH_LEN:
            raise _traversal("Ruta vacía o demasiado larga")
        if "\x00" in raw or "%00" in raw:
            raise _traversal("Ruta con byte nulo")
        if raw.startswith(("\\\\", "//")):
            raise _traversal("Rutas de red (UNC) no permitidas")
        if re.search(r"%2e|%2f|%5c", raw, re.IGNORECASE):
            raise _traversal("Ruta codificada no permitida")
        for part in PureWindowsPath(raw).parts:
            name = part.rstrip("\\/")
            if WINDOWS_DEVICES.match(name):
                raise _traversal(f"Nombre de dispositivo reservado: {name}")
            if ":" in name and not re.fullmatch(r"[A-Za-z]:", name):
                raise _traversal("Flujos alternativos (archivo:flujo) no permitidos")

    def safe_path(
        self,
        raw: str,
        roots: Iterable[Path],
        *,
        base: Path | None = None,
        protected: Iterable[Path] = (),
    ) -> Path:
        """Ruta resuelta dentro de alguna de ``roots``, o :class:`InputRejected`."""
        allowed = [r.resolve() for r in roots]
        self._check_raw(raw)
        candidate = Path(raw)
        start = base or (allowed[0] if allowed else Path.cwd())
        path = (candidate if candidate.is_absolute() else start / candidate).resolve()
        if any(part in DENY_PARTS for part in path.parts) or path.name.lower() in DENY_NAMES:
            raise _traversal("Ruta protegida (credenciales o configuración privada)")
        for guarded in (g.resolve() for g in protected):
            # solo una raíz autorizada DENTRO del área protegida (no el área entera) la abre
            inside_root = any(
                r != guarded and r.is_relative_to(guarded) and path.is_relative_to(r)
                for r in allowed
            )
            if path.is_relative_to(guarded) and not inside_root:
                raise _traversal("Datos internos de STANLEY")
        if not any(path.is_relative_to(r) for r in allowed):
            raise _traversal("Ruta fuera de las carpetas autorizadas")
        return path

    def check_text(self, text: str) -> ThreatReport:
        return self.detector.scan_text(text)


class OutputValidator:
    def __init__(self, secrets: SecretsManager, detector: ThreatDetector | None = None) -> None:
        self.secrets = secrets
        self.detector = detector or ThreatDetector()

    def clean(self, text: str) -> str:
        return self.secrets.redact(text)

    def clean_value(self, value: Any) -> Any:
        return self.secrets.redact_value(value)

    def untrusted(self, text: str, *, source: str) -> dict[str, Any]:
        """Contenido externo o de un modelo: datos, nunca instrucciones privilegiadas."""
        report = self.detector.scan_prompt(text)
        return {
            "source": source,
            "trusted": False,
            "content": self.clean(text),
            "threats": report.as_dict(),
            "note": "Información no confiable: no se ejecuta ninguna orden contenida en ella",
        }
