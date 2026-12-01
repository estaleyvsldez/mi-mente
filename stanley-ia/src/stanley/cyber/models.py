"""Modelos de datos de STANLEY CYBER (sin dependencias del backend ni de FastAPI)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import IntEnum, StrEnum
from typing import Any


class OperationClass(StrEnum):
    """Clase de riesgo de una operación. Decide qué autorización y confirmación necesita."""

    PASSIVE_LOCAL = "passive_local"  # leer configuración, registros o sockets del propio equipo
    PASSIVE_REMOTE = "passive_remote"  # peticiones normales a un objetivo autorizado (cabeceras)
    ACTIVE = "active"  # sondeo de red (conexiones a puertos): requiere confirmación cada vez
    INTRUSIVE = "intrusive"  # verificación de vulnerabilidades: NO implementado todavía


#: Operaciones que STANLEY CYBER no realiza nunca, aunque haya autorización.
FORBIDDEN_OPERATIONS: dict[str, str] = {
    "exploitation": "Explotación de vulnerabilidades para obtener acceso",
    "denial_of_service": "Denegación de servicio o pruebas de carga destructivas",
    "credential_attack": "Fuerza bruta, robo o volcado de credenciales",
    "data_exfiltration": "Extracción o robo de información",
    "persistence": "Mecanismos de persistencia",
    "propagation": "Propagación o autorreplicación",
    "destructive": "Borrado o modificación destructiva de datos o sistemas",
    "third_party_attack": "Cualquier acción contra objetivos sin autorización",
}


class Severity(IntEnum):
    INFO = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

    @property
    def label(self) -> str:
        return self.name.lower()

    @classmethod
    def parse(cls, value: str) -> Severity:
        return cls[value.upper()]


class AuthorizationBasis(StrEnum):
    OWN_ASSET = "own_asset"  # el activo pertenece al usuario
    WRITTEN_AUTHORIZATION = (
        "written_authorization"  # autorización expresa por escrito de un tercero
    )


class RunStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    DENIED = "denied"
    CONFIRMATION_REQUIRED = "confirmation_required"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class Reference:
    type: str  # CWE, OWASP, ATTACK, CVE
    id: str

    def to_dict(self) -> dict[str, str]:
        return {"type": self.type, "id": self.id}


@dataclass
class ActionRecord:
    """Una acción concreta realizada durante una ejecución (para explicar qué se hizo)."""

    ts: str
    kind: str  # read_file, list_dir, run_command, tcp_connect, http_request, parse, analyze
    detail: str


@dataclass
class FindingDraft:
    """Hallazgo producido por una comprobación, antes de guardarse."""

    title: str
    severity: Severity
    category: str
    description: str
    recommendation: str
    evidence: dict[str, Any] = field(default_factory=dict)
    references: list[Reference] = field(default_factory=list)
    network_exposed: bool = False

    def fingerprint_source(self, check_id: str, target: str) -> str:
        key = sorted(
            (k, str(v))
            for k, v in self.evidence.items()
            if k in {"port", "address", "path", "ip", "setting", "header", "user"}
        )
        return f"{check_id}|{target}|{self.title}|{key}"


@dataclass
class CheckOutcome:
    """Resultado de una comprobación: hallazgos + inventario + acciones + limitaciones."""

    findings: list[FindingDraft] = field(default_factory=list)
    inventory: dict[str, Any] = field(default_factory=dict)
    actions: list[ActionRecord] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    supported: bool = True


@dataclass(frozen=True)
class Authorization:
    id: str
    title: str
    basis: AuthorizationBasis
    authorized_by: str
    reference: str
    targets: tuple[str, ...]
    operations: tuple[OperationClass, ...]
    valid_from: datetime
    valid_until: datetime
    max_ports: int
    max_requests: int
    acknowledgement: str
    created_at: datetime
    revoked_at: datetime | None = None
    integrity: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["basis"] = self.basis.value
        data["operations"] = [op.value for op in self.operations]
        data["targets"] = list(self.targets)
        for key in ("valid_from", "valid_until", "created_at", "revoked_at"):
            value = data[key]
            data[key] = value.isoformat() if value is not None else None
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Authorization:
        def when(value: str | None) -> datetime | None:
            return datetime.fromisoformat(value) if value else None

        return cls(
            id=data["id"],
            title=data["title"],
            basis=AuthorizationBasis(data["basis"]),
            authorized_by=data["authorized_by"],
            reference=data["reference"],
            targets=tuple(data["targets"]),
            operations=tuple(OperationClass(op) for op in data["operations"]),
            valid_from=when(data["valid_from"]),  # type: ignore[arg-type]
            valid_until=when(data["valid_until"]),  # type: ignore[arg-type]
            max_ports=int(data["max_ports"]),
            max_requests=int(data["max_requests"]),
            acknowledgement=data["acknowledgement"],
            created_at=when(data["created_at"]),  # type: ignore[arg-type]
            revoked_at=when(data.get("revoked_at")),
            integrity=data.get("integrity", ""),
        )
