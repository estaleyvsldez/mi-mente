"""Sistema de autorizaciones obligatorio de STANLEY CYBER.

Antes de cualquier comprobación:

1. Se identifica el objetivo (:func:`parse_target`).
2. Se exige una autorización vigente que lo cubra (propiedad o permiso escrito de un tercero).
3. La autorización define alcance (objetivos), operaciones permitidas, límites y validez.
4. Se registra (almacén + auditoría del núcleo) con una huella SHA-256 que detecta alteraciones.
5. Las operaciones **activas** exigen además una confirmación de un solo uso, ligada a la
   comprobación, el objetivo y los parámetros exactos, que caduca a los 10 minutos.
6. Las operaciones prohibidas (explotación, DoS, credenciales, exfiltración, persistencia,
   propagación, destrucción, terceros) no existen como comprobación y se rechazan siempre.

Se reutiliza el ``PermissionPolicy`` del núcleo: la confirmación es una aprobación N2 de un solo uso
para un objetivo exacto; una petición con origen no confiable (p. ej. un modelo de IA) nunca puede
apoyarse en aprobaciones permanentes, y un actor de IA no puede confirmar.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from stanley.cyber.models import (
    FORBIDDEN_OPERATIONS,
    Authorization,
    AuthorizationBasis,
    OperationClass,
)
from stanley.cyber.store import CyberStore
from stanley.cyber.targets import Target, TargetError, covered_by, parse_target
from stanley.kernel import Action, ActionRequest, AuditLog, Level, PermissionPolicy
from stanley.kernel.ids import new_id, utc_now

ACTION_PREFIX = "cyber."
LEVELS = {
    OperationClass.PASSIVE_LOCAL: Level.N1,
    OperationClass.PASSIVE_REMOTE: Level.N1,
    OperationClass.ACTIVE: Level.N2,
    OperationClass.INTRUSIVE: Level.N2,
}
AI_ACTORS = frozenset({"ai", "model", "stanley-ai"})


class AuthorizationError(Exception):
    """La operación no está autorizada (motivo en el mensaje)."""


class ConfirmationRequired(Exception):
    def __init__(self, confirmation: PendingConfirmation) -> None:
        super().__init__("La operación activa requiere confirmación")
        self.confirmation = confirmation


@dataclass(frozen=True)
class PendingConfirmation:
    id: str
    binding: str
    check_id: str
    target: str
    authorization_id: str
    summary: str
    expires_at: datetime


def actions_for_kernel() -> list[Action]:
    actions = [
        Action(f"{ACTION_PREFIX}{op.value}", level, f"STANLEY CYBER: operación {op.value}")
        for op, level in LEVELS.items()
    ]
    actions += [
        Action(f"{ACTION_PREFIX}forbidden.{name}", Level.FORBIDDEN, description)
        for name, description in FORBIDDEN_OPERATIONS.items()
    ]
    return actions


def _integrity(data: dict[str, object]) -> str:
    payload = {k: v for k, v in data.items() if k not in {"integrity", "revoked_at"}}
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AuthorizationService:
    def __init__(
        self,
        store: CyberStore,
        policy: PermissionPolicy,
        audit: AuditLog,
        *,
        max_days: int = 30,
        confirmation_ttl: int = 600,
    ) -> None:
        self.store = store
        self.policy = policy
        self.audit = audit
        self.max_days = max_days
        self.confirmation_ttl = confirmation_ttl
        self._pending: dict[str, PendingConfirmation] = {}
        policy.register_many(actions_for_kernel())

    # --- alta y baja ----------------------------------------------------------------------------
    def create(
        self,
        *,
        title: str,
        basis: AuthorizationBasis,
        authorized_by: str,
        targets: list[str],
        operations: list[OperationClass],
        days: int,
        acknowledgement: str,
        reference: str = "",
        max_ports: int = 25,
        max_requests: int = 50,
    ) -> Authorization:
        parsed = self._validate(targets, operations, basis, reference, days, acknowledgement)
        if not 1 <= max_ports <= 100 or not 1 <= max_requests <= 1000:
            raise AuthorizationError("Límites fuera de rango (puertos 1-100, peticiones 1-1000)")
        now = utc_now()
        authorization = Authorization(
            id=new_id("auth"),
            title=title.strip(),
            basis=basis,
            authorized_by=authorized_by.strip(),
            reference=reference.strip(),
            targets=tuple(str(t) for t in parsed),
            operations=tuple(sorted(set(operations), key=lambda op: op.value)),
            valid_from=now,
            valid_until=now + timedelta(days=days),
            max_ports=max_ports,
            max_requests=max_requests,
            acknowledgement=acknowledgement.strip(),
            created_at=now,
        )
        data = authorization.to_dict()
        authorization = replace(authorization, integrity=_integrity(data))
        self.store.save_authorization(authorization)
        self.audit.append(
            "cyber.authorization.created",
            authorized_by,
            {
                "id": authorization.id,
                "targets": list(authorization.targets),
                "operations": [op.value for op in authorization.operations],
                "basis": basis.value,
            },
        )
        return authorization

    def _validate(
        self,
        targets: list[str],
        operations: list[OperationClass],
        basis: AuthorizationBasis,
        reference: str,
        days: int,
        acknowledgement: str,
    ) -> list[Target]:
        if not targets or not operations:
            raise AuthorizationError("Hay que indicar al menos un objetivo y una operación")
        if OperationClass.INTRUSIVE in operations:
            raise AuthorizationError("Las operaciones intrusivas no están disponibles todavía")
        if not 1 <= days <= self.max_days:
            raise AuthorizationError(f"La vigencia debe estar entre 1 y {self.max_days} días")
        if len(acknowledgement.strip()) < 20:
            raise AuthorizationError(
                "Falta la declaración: confirma por escrito que el objetivo es tuyo o que tienes "
                "autorización expresa (mínimo 20 caracteres)"
            )
        try:
            parsed = [parse_target(t) for t in targets]
        except TargetError as exc:
            raise AuthorizationError(str(exc)) from None
        if basis is AuthorizationBasis.WRITTEN_AUTHORIZATION and not reference.strip():
            raise AuthorizationError("Una autorización de terceros necesita una referencia")
        public = [str(t) for t in parsed if t.is_public]
        if public and not reference.strip():
            raise AuthorizationError(
                f"Objetivos públicos {public}: indica la referencia que prueba la autorización"
            )
        return parsed

    def revoke(self, authorization_id: str, actor: str) -> Authorization:
        authorization = self.get(authorization_id)
        revoked = replace(authorization, revoked_at=utc_now())
        self.store.save_authorization(revoked)
        self.audit.append("cyber.authorization.revoked", actor, {"id": authorization_id})
        return revoked

    def get(self, authorization_id: str) -> Authorization:
        authorization = self.store.get_authorization(authorization_id)
        if authorization is None:
            raise AuthorizationError(f"Autorización desconocida: {authorization_id}")
        if _integrity(authorization.to_dict()) != authorization.integrity:
            raise AuthorizationError(
                "La autorización ha sido alterada (huella SHA-256 no coincide)"
            )
        return authorization

    # --- comprobación ---------------------------------------------------------------------------
    def check(
        self,
        *,
        authorization_id: str,
        target: Target,
        operation: OperationClass,
        check_id: str,
        params_digest: str,
        actor: str,
        confirmation_id: str | None = None,
    ) -> Authorization:
        """Lanza :class:`AuthorizationError` o :class:`ConfirmationRequired` si no se puede."""
        authorization = self.get(authorization_id)
        self._check_scope(authorization, target, operation)
        untrusted = actor.lower() in AI_ACTORS
        request = ActionRequest(
            f"{ACTION_PREFIX}{operation.value}",
            actor,
            target=self._binding(authorization_id, check_id, str(target), params_digest),
            untrusted_origin=untrusted,
        )
        if operation is OperationClass.ACTIVE:
            self._use_confirmation(confirmation_id, request.target or "")
        decision = self.policy.authorize(request)
        self.audit.append(
            "cyber.permission",
            actor,
            {
                "check": check_id,
                "target": str(target),
                "operation": operation.value,
                "authorization": authorization_id,
                "outcome": decision.outcome.value,
            },
        )
        if not decision.allowed:
            if operation is OperationClass.ACTIVE:
                raise ConfirmationRequired(
                    self._new_confirmation(authorization, check_id, target, request.target or "")
                )
            raise AuthorizationError(f"Denegado por la política: {decision.reason}")
        return authorization

    def _check_scope(
        self, authorization: Authorization, target: Target, operation: OperationClass
    ) -> None:
        now = utc_now()
        if authorization.revoked_at is not None:
            raise AuthorizationError("La autorización está revocada")
        if not authorization.valid_from <= now <= authorization.valid_until:
            raise AuthorizationError("La autorización no está vigente")
        if operation not in authorization.operations:
            raise AuthorizationError(
                f"Operación {operation.value} no permitida por la autorización"
            )
        allowed = [parse_target(t) for t in authorization.targets]
        if not any(covered_by(target, a) for a in allowed):
            raise AuthorizationError(f"El objetivo {target} está fuera del alcance autorizado")

    @staticmethod
    def _binding(authorization_id: str, check_id: str, target: str, params_digest: str) -> str:
        raw = f"{authorization_id}|{check_id}|{target}|{params_digest}"
        return "cyber:" + hashlib.sha256(raw.encode()).hexdigest()[:32]

    def _new_confirmation(
        self, authorization: Authorization, check_id: str, target: Target, binding: str
    ) -> PendingConfirmation:
        pending = PendingConfirmation(
            id=new_id("conf"),
            binding=binding,
            check_id=check_id,
            target=str(target),
            authorization_id=authorization.id,
            summary=f"Ejecutar '{check_id}' (operación ACTIVA) contra {target} "
            f"bajo la autorización '{authorization.title}'",
            expires_at=utc_now() + timedelta(seconds=self.confirmation_ttl),
        )
        self._pending[pending.id] = pending
        return pending

    def confirm(self, confirmation_id: str, approved_by: str) -> PendingConfirmation:
        """Confirmación humana. Un actor de IA nunca puede confirmar."""
        if approved_by.strip().lower() in AI_ACTORS or not approved_by.strip():
            raise AuthorizationError("Solo una persona puede confirmar una operación activa")
        pending = self._pending.get(confirmation_id)
        if pending is None or pending.expires_at < utc_now():
            self._pending.pop(confirmation_id, None)
            raise AuthorizationError("Confirmación inexistente o caducada")
        self.policy.grant(
            f"{ACTION_PREFIX}{OperationClass.ACTIVE.value}",
            approved_by,
            target=pending.binding,
            ttl=timedelta(seconds=self.confirmation_ttl),
            single_use=True,
        )
        self.audit.append(
            "cyber.confirmation.approved",
            approved_by,
            {"confirmation": confirmation_id, "check": pending.check_id, "target": pending.target},
        )
        return pending

    def _use_confirmation(self, confirmation_id: str | None, binding: str) -> None:
        if confirmation_id is None:
            return
        pending = self._pending.get(confirmation_id)
        if pending is None or pending.binding != binding:
            raise AuthorizationError("La confirmación no corresponde a esta operación")
        del self._pending[confirmation_id]
