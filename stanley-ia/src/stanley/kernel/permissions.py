"""Sistema de permisos por niveles (diseño del Bloque 1).

* **N0 – Lectura:** automático.
* **N1 – Escritura en sandbox:** automático y auditado.
* **N2 – Acción local con efecto:** requiere aprobación. Se admiten aprobaciones permanentes
  revocables, salvo cuando la petición nace de contenido no confiable: entonces solo vale una
  aprobación de un solo uso para ese objetivo exacto.
* **N3 – Acción externa o irreversible:** aprobación de un solo uso, para un objetivo exacto y con
  segundo factor, cada vez.
* **PROHIBIDO:** nunca se permite.

Reglas transversales:

* Denegar por defecto: una acción no registrada se deniega.
* El nivel de una acción no se puede cambiar después de registrarla (nadie puede "rebajarla").
* Interruptor de parada: con la política congelada solo se permiten acciones N0.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import IntEnum, StrEnum

from stanley.kernel.audit import AuditLog
from stanley.kernel.errors import ApprovalRequired, PermissionDenied
from stanley.kernel.ids import new_id, utc_now


class Level(IntEnum):
    N0 = 0
    N1 = 1
    N2 = 2
    N3 = 3
    FORBIDDEN = 99


class Outcome(StrEnum):
    ALLOW = "allow"
    NEEDS_APPROVAL = "needs_approval"
    DENY = "deny"


@dataclass(frozen=True)
class Action:
    name: str
    level: Level
    description: str


@dataclass(frozen=True)
class ActionRequest:
    action: str
    actor: str
    target: str | None = None
    untrusted_origin: bool = False
    """``True`` si la petición se originó a partir de contenido externo no confiable."""


@dataclass(frozen=True)
class Approval:
    id: str
    action: str
    target: str | None
    granted_by: str
    granted_at: datetime
    expires_at: datetime | None
    single_use: bool
    second_factor: bool

    def is_valid(self, now: datetime) -> bool:
        return self.expires_at is None or now < self.expires_at

    def covers(self, request: ActionRequest) -> bool:
        if self.action != request.action:
            return False
        return self.target is None or self.target == request.target


@dataclass(frozen=True)
class Decision:
    outcome: Outcome
    reason: str
    level: Level | None
    approval_id: str | None = None

    @property
    def allowed(self) -> bool:
        return self.outcome is Outcome.ALLOW


#: Acciones conocidas en el Bloque 3. Las etapas posteriores registran las suyas.
DEFAULT_ACTIONS: tuple[Action, ...] = (
    Action("code.read", Level.N0, "Leer archivos de código del espacio de trabajo"),
    Action("code.analyze", Level.N0, "Analizar código sin ejecutarlo"),
    Action("workspace.write", Level.N1, "Crear o modificar archivos dentro del espacio de trabajo"),
    Action("code.execute.sandboxed", Level.N1, "Ejecutar código en un sandbox aislado"),
    Action("git.commit.local", Level.N1, "Crear commits en un repositorio local"),
    Action("deps.install", Level.N2, "Instalar dependencias desde registros oficiales"),
    Action("fs.write.outside_workspace", Level.N2, "Escribir fuera del espacio de trabajo"),
    Action("code.execute.unsandboxed", Level.N2, "Ejecutar código sin aislamiento"),
    Action("git.push", Level.N3, "Publicar cambios en un repositorio remoto"),
    Action("github.write", Level.N3, "Crear PR, issues o comentarios en GitHub"),
    Action("fs.delete.bulk", Level.FORBIDDEN, "Borrado masivo de archivos"),
    Action("system.disable_security", Level.FORBIDDEN, "Desactivar antivirus o cortafuegos"),
)


@dataclass
class PermissionPolicy:
    """Registro de acciones, aprobaciones e interruptor de parada."""

    _actions: dict[str, Action] = field(default_factory=dict)
    _approvals: dict[str, Approval] = field(default_factory=dict)
    _frozen: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @classmethod
    def with_defaults(cls) -> PermissionPolicy:
        policy = cls()
        policy.register_many(DEFAULT_ACTIONS)
        return policy

    # --- acciones -----------------------------------------------------------------------------
    def register(self, action: Action) -> None:
        existing = self._actions.get(action.name)
        if existing is not None and existing.level != action.level:
            raise PermissionDenied(
                f"La acción {action.name!r} ya está registrada con nivel {existing.level.name}; "
                "no se puede cambiar su nivel"
            )
        self._actions[action.name] = action

    def register_many(self, actions: Iterable[Action]) -> None:
        for action in actions:
            self.register(action)

    def action(self, name: str) -> Action | None:
        return self._actions.get(name)

    def actions(self) -> list[Action]:
        return sorted(self._actions.values(), key=lambda a: (a.level, a.name))

    # --- interruptor de parada ----------------------------------------------------------------
    @property
    def frozen(self) -> bool:
        return self._frozen

    def freeze(self) -> None:
        self._frozen = True

    def unfreeze(self) -> None:
        self._frozen = False

    # --- aprobaciones -------------------------------------------------------------------------
    def grant(
        self,
        action: str,
        granted_by: str,
        *,
        target: str | None = None,
        ttl: timedelta | None = timedelta(minutes=15),
        single_use: bool = True,
        second_factor: bool = False,
    ) -> Approval:
        registered = self._actions.get(action)
        if registered is None:
            raise PermissionDenied(f"No se puede aprobar una acción desconocida: {action!r}")
        if registered.level is Level.FORBIDDEN:
            raise PermissionDenied(f"La acción {action!r} está prohibida y no admite aprobaciones")
        if registered.level is Level.N3 and (
            not single_use or target is None or not second_factor or ttl is None
        ):
            raise PermissionDenied(
                "Las acciones N3 solo admiten aprobaciones de un solo uso, con objetivo "
                "exacto, segundo factor y caducidad"
            )
        now = utc_now()
        approval = Approval(
            id=new_id("apr"),
            action=action,
            target=target,
            granted_by=granted_by,
            granted_at=now,
            expires_at=None if ttl is None else now + ttl,
            single_use=single_use,
            second_factor=second_factor,
        )
        with self._lock:
            self._approvals[approval.id] = approval
        return approval

    def revoke(self, approval_id: str) -> bool:
        with self._lock:
            return self._approvals.pop(approval_id, None) is not None

    # --- decisión -----------------------------------------------------------------------------
    def authorize(self, request: ActionRequest, *, now: datetime | None = None) -> Decision:
        """Decide sobre una petición. Si usa una aprobación de un solo uso, la consume."""
        moment = now or utc_now()
        action = self._actions.get(request.action)
        if action is None:
            return Decision(Outcome.DENY, "acción desconocida (denegar por defecto)", None)
        if action.level is Level.FORBIDDEN:
            return Decision(Outcome.DENY, "acción prohibida", action.level)
        if self._frozen and action.level > Level.N0:
            return Decision(Outcome.DENY, "interruptor de parada activo", action.level)
        if action.level <= Level.N1:
            return Decision(Outcome.ALLOW, f"nivel {action.level.name} automático", action.level)
        with self._lock:
            approval = self._find_approval(action, request, moment)
            if approval is None:
                return Decision(
                    Outcome.NEEDS_APPROVAL, _missing_reason(action, request), action.level
                )
            if approval.single_use:
                del self._approvals[approval.id]
        return Decision(Outcome.ALLOW, "aprobación válida", action.level, approval.id)

    def _find_approval(
        self, action: Action, request: ActionRequest, now: datetime
    ) -> Approval | None:
        strict = action.level is Level.N3 or request.untrusted_origin
        for approval in list(self._approvals.values()):
            if not approval.is_valid(now):
                del self._approvals[approval.id]
                continue
            if not approval.covers(request):
                continue
            if strict and (not approval.single_use or approval.target != request.target):
                continue
            if action.level is Level.N3 and not approval.second_factor:
                continue
            return approval
        return None


def _missing_reason(action: Action, request: ActionRequest) -> str:
    if action.level is Level.N3:
        return "N3: requiere aprobación de un solo uso con segundo factor para este objetivo"
    if request.untrusted_origin:
        return "N2 con origen no confiable: requiere aprobación de un solo uso para este objetivo"
    return "N2: requiere aprobación"


class PermissionGuard:
    """Une política y auditoría: toda decisión queda registrada."""

    def __init__(self, policy: PermissionPolicy, audit: AuditLog) -> None:
        self.policy = policy
        self.audit = audit

    def authorize(self, request: ActionRequest) -> Decision:
        decision = self.policy.authorize(request)
        self.audit.append(
            "permission.decision",
            request.actor,
            {
                "action": request.action,
                "target": request.target,
                "untrusted_origin": request.untrusted_origin,
                "outcome": decision.outcome.value,
                "level": None if decision.level is None else decision.level.name,
                "reason": decision.reason,
                "approval_id": decision.approval_id,
            },
        )
        return decision

    def require(self, request: ActionRequest) -> Decision:
        """Como :meth:`authorize`, pero lanza una excepción si la acción no está permitida."""
        decision = self.authorize(request)
        if decision.outcome is Outcome.NEEDS_APPROVAL:
            raise ApprovalRequired(f"{request.action}: {decision.reason}")
        if decision.outcome is Outcome.DENY:
            raise PermissionDenied(f"{request.action}: {decision.reason}")
        return decision
