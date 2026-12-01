"""``CyberService``: API interna de STANLEY CYBER (la usarán STANLEY CORE, el backend y la CLI).

Cada ejecución sigue SIEMPRE este orden y queda registrada (almacén propio + auditoría del núcleo):

1. comprobación conocida e implementada (las operaciones prohibidas no existen);
2. objetivo válido y del tipo que admite la comprobación;
3. plataforma soportada y nivel de aislamiento disponible;
4. autorización vigente que cubre objetivo y operación (+ confirmación humana si es ACTIVA);
5. ejecución con registro de cada acción realizada;
6. hallazgos con referencias, riesgo y deduplicación; explicación de lo que se hizo.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from stanley.cyber.ai import CyberAnalyst, RuleBasedAnalyst
from stanley.cyber.analysis import correlate, posture, prioritize, risk_score
from stanley.cyber.authorization import (
    AuthorizationError,
    AuthorizationService,
    ConfirmationRequired,
)
from stanley.cyber.checks import CheckContext, default_registry
from stanley.cyber.checks.base import CheckRegistry, CheckSpec
from stanley.cyber.config import CyberSettings
from stanley.cyber.knowledge import KnowledgeBase
from stanley.cyber.models import Authorization, FindingDraft, RunStatus
from stanley.cyber.runner import IsolationProvider, IsolationUnavailable
from stanley.cyber.store import CyberStore
from stanley.cyber.targets import Target, TargetError, parse_target
from stanley.kernel import AuditLog, PermissionPolicy, Settings
from stanley.kernel.audit import redact
from stanley.kernel.ids import new_id, utc_now

VERSION = "0.1.0"
FINDING_STATUSES = frozenset({"open", "accepted", "fixed", "false_positive"})
MAX_PARAMS_BYTES = 4096


class CyberError(Exception):
    """Petición inválida a STANLEY CYBER."""


class CyberService:
    def __init__(
        self,
        settings: CyberSettings,
        *,
        audit: AuditLog | None = None,
        policy: PermissionPolicy | None = None,
        registry: CheckRegistry | None = None,
        isolation: IsolationProvider | None = None,
        analyst: CyberAnalyst | None = None,
    ) -> None:
        self.settings = settings
        self.store = CyberStore(settings.db_path)
        self.audit = audit or AuditLog(settings.kernel.audit_path)
        self.registry = registry or default_registry()
        self.isolation = isolation or IsolationProvider()
        self.analyst: CyberAnalyst = analyst or RuleBasedAnalyst()
        self.authorizations = AuthorizationService(
            self.store,
            policy or PermissionPolicy.with_defaults(),
            self.audit,
            max_days=settings.max_authorization_days,
            confirmation_ttl=settings.confirmation_ttl_seconds,
        )
        self.kb = KnowledgeBase(self.store)
        self.kb.seed()

    @classmethod
    def open(cls, kernel: Settings | None = None, **kwargs: Any) -> CyberService:
        settings = CyberSettings.load(kernel)
        settings.kernel.ensure_dirs()
        return cls(settings, **kwargs)

    def close(self) -> None:
        self.store.close()

    # --- catálogo ---------------------------------------------------------------------------
    def checks(self) -> list[dict[str, Any]]:
        return [spec.describe() for spec in self.registry.all()]

    # --- ejecución --------------------------------------------------------------------------
    def run_check(
        self,
        check_id: str,
        target: str,
        authorization_id: str,
        *,
        actor: str,
        params: dict[str, Any] | None = None,
        confirmation_id: str | None = None,
    ) -> dict[str, Any]:
        params = params or {}
        run: dict[str, Any] = {
            "id": new_id("run"),
            "check_id": check_id,
            "target": target,
            "authorization_id": authorization_id,
            "actor": actor,
            "params": redact(params),
            "requested_at": utc_now().isoformat(),
            "actions": [],
            "findings": [],
            "inventory": {},
            "limitations": [],
        }
        try:
            spec, parsed = self._prepare(check_id, target, params)
            run.update(title=spec.title, operation=spec.operation.value, phase=spec.phase)
            authorization = self.authorizations.check(
                authorization_id=authorization_id,
                target=parsed,
                operation=spec.operation,
                check_id=check_id,
                params_digest=_digest(params),
                actor=actor,
                confirmation_id=confirmation_id,
            )
        except ConfirmationRequired as pending:
            conf = pending.confirmation
            run.update(
                status=RunStatus.CONFIRMATION_REQUIRED.value,
                confirmation={
                    "id": conf.id,
                    "summary": conf.summary,
                    "expires_at": conf.expires_at.isoformat(),
                },
            )
            return self._finish(run)
        except (AuthorizationError, CyberError, TargetError) as exc:
            run.update(status=RunStatus.DENIED.value, error=str(exc))
            return self._finish(run)
        except IsolationUnavailable as exc:
            run.update(status=RunStatus.UNSUPPORTED.value, error=str(exc))
            return self._finish(run)
        if not spec.supports_platform():
            run.update(
                status=RunStatus.UNSUPPORTED.value,
                error=f"'{check_id}' no está soportada en esta plataforma",
            )
            return self._finish(run)
        return self._execute(run, spec, parsed, params, authorization)

    def _prepare(
        self, check_id: str, target: str, params: dict[str, Any]
    ) -> tuple[CheckSpec, Target]:
        spec = self.registry.get(check_id)
        if spec is None:
            raise CyberError(f"Comprobación desconocida o no permitida: {check_id!r}")
        if len(json.dumps(params, default=str)) > MAX_PARAMS_BYTES:
            raise CyberError("Parámetros demasiado grandes")
        parsed = parse_target(target)
        if parsed.kind not in spec.target_kinds:
            kinds = ", ".join(sorted(k.value for k in spec.target_kinds))
            raise CyberError(f"'{check_id}' solo admite objetivos de tipo: {kinds}")
        self.isolation.require(spec.isolation)
        return spec, parsed

    def _execute(
        self,
        run: dict[str, Any],
        spec: CheckSpec,
        target: Target,
        params: dict[str, Any],
        authorization: Authorization,
    ) -> dict[str, Any]:
        ctx = CheckContext(target, params, self.settings, authorization)
        started = time.perf_counter()
        run["started_at"] = utc_now().isoformat()
        try:
            spec.run(ctx)
            status = RunStatus.COMPLETED if ctx.outcome.supported else RunStatus.UNSUPPORTED
            run["status"] = status.value
        except Exception as exc:  # una comprobación rota no tumba el servicio
            run.update(status=RunStatus.FAILED.value, error=f"{type(exc).__name__}: {exc}")
        run["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
        run["actions"] = [vars(a) for a in ctx.outcome.actions]
        run["inventory"] = redact(ctx.outcome.inventory)
        run["limitations"] = ctx.outcome.limitations
        run["findings"] = [
            self._store_finding(d, spec, str(target), run["id"]) for d in ctx.outcome.findings
        ]
        if run["status"] == RunStatus.COMPLETED.value:
            run["resolved"] = self._resolve_missing(
                spec.id, str(target), run["findings"], run["id"]
            )
        run["explanation"] = self._explain(run, spec, target)
        return self._finish(run)

    def _store_finding(self, draft: FindingDraft, spec: CheckSpec, target: str, run_id: str) -> str:
        fingerprint = hashlib.sha256(
            draft.fingerprint_source(spec.id, target).encode()
        ).hexdigest()[:24]
        finding_id = f"fnd_{fingerprint}"
        now = utc_now().isoformat()
        existing = self.store.get_finding(finding_id)
        references = [self._reference(r.type, r.id) for r in draft.references]
        data = {
            "id": finding_id,
            "check_id": spec.id,
            "target": target,
            "title": draft.title,
            "severity": draft.severity.label,
            "category": draft.category,
            "description": draft.description,
            "recommendation": draft.recommendation,
            "evidence": redact(draft.evidence),
            "references": references,
            "risk": risk_score(draft.severity, draft.network_exposed),
            "network_exposed": draft.network_exposed,
            "status": existing["status"] if existing else "open",
            "first_seen": existing["first_seen"] if existing else now,
            "last_seen": now,
            "occurrences": (existing["occurrences"] + 1) if existing else 1,
            "last_run_id": run_id,
        }
        self.store.save_finding(finding_id, data)
        return finding_id

    def _resolve_missing(
        self, check_id: str, target: str, current: list[str], run_id: str
    ) -> list[str]:
        """Hallazgos abiertos de esta comprobación y objetivo que ya no se reproducen → fixed."""
        resolved = []
        for finding in self.store.list_findings(check_id=check_id, status="open"):
            if finding["target"] == target and finding["id"] not in current:
                finding.update(
                    status="fixed", resolved_by_run=run_id, resolved_at=utc_now().isoformat()
                )
                self.store.save_finding(finding["id"], finding)
                resolved.append(finding["id"])
        return resolved

    def _reference(self, ref_type: str, ref_id: str) -> dict[str, Any]:
        kb_type = {"CWE": "cwe", "OWASP": "owasp", "ATTACK": "attack", "CVE": "cve"}[ref_type]
        entry = self.kb.get(kb_type, ref_id)
        return {
            "type": ref_type,
            "id": ref_id,
            "title": entry["title"] if entry else None,
            "url": entry["source"]["url"] if entry else None,
        }

    def _explain(self, run: dict[str, Any], spec: CheckSpec, target: Target) -> str:
        actions = run["actions"]
        kinds = sorted({a["kind"] for a in actions})
        text = (
            f"Ejecuté '{spec.title}' ({spec.operation.value}) sobre {target} con "
            f"{len(actions)} acciones ({', '.join(kinds) or 'ninguna'}); "
            f"{len(run['findings'])} hallazgos."
        )
        if run.get("error"):
            text += f" Error: {run['error']}."
        if run["limitations"]:
            text += " Limitaciones: " + " ".join(run["limitations"])
        return text

    def _finish(self, run: dict[str, Any]) -> dict[str, Any]:
        run["finished_at"] = utc_now().isoformat()
        self.store.save_run(run["id"], run)
        self.audit.append(
            "cyber.run",
            run["actor"],
            {
                "run": run["id"],
                "check": run["check_id"],
                "target": run["target"],
                "status": run["status"],
                "findings": len(run["findings"]),
            },
        )
        return run

    def confirm(self, confirmation_id: str, approved_by: str) -> dict[str, Any]:
        pending = self.authorizations.confirm(confirmation_id, approved_by)
        return {
            "confirmation_id": pending.id,
            "check_id": pending.check_id,
            "target": pending.target,
            "approved_by": approved_by,
            "next": "Repite la petición de ejecución con este confirmation_id",
        }

    # --- consultas --------------------------------------------------------------------------
    def get_run(self, run_id: str) -> dict[str, Any] | None:
        return self.store.get_run(run_id)

    def list_runs(
        self, *, check_id: str | None = None, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        return self.store.list_runs(limit, check_id=check_id, status=status)

    def list_findings(
        self, *, severity: str | None = None, status: str | None = None, check_id: str | None = None
    ) -> list[dict[str, Any]]:
        return prioritize(
            self.store.list_findings(severity=severity, status=status, check_id=check_id)
        )

    def set_finding_status(self, finding_id: str, status: str, actor: str) -> dict[str, Any]:
        if status not in FINDING_STATUSES:
            raise CyberError(f"Estado inválido: {status}")
        finding = self.store.get_finding(finding_id)
        if finding is None:
            raise CyberError(f"Hallazgo desconocido: {finding_id}")
        finding["status"] = status
        self.store.save_finding(finding_id, finding)
        self.audit.append("cyber.finding.status", actor, {"finding": finding_id, "status": status})
        return finding

    def find_authorization(self, target: str, operation: str) -> dict[str, Any] | None:
        """Autorización VIGENTE que cubre ``target`` para ``operation`` (solo lectura).

        La usa STANLEY CORE: nunca crea autorizaciones; si no hay ninguna, se lo dice al usuario.
        """
        from stanley.cyber.models import OperationClass
        from stanley.cyber.targets import covered_by

        parsed, op = parse_target(target), OperationClass(operation)
        now = utc_now()
        for authorization in self.store.list_authorizations():
            if authorization.revoked_at is not None or not (
                authorization.valid_from <= now <= authorization.valid_until
            ):
                continue
            if op in authorization.operations and any(
                covered_by(parsed, parse_target(t)) for t in authorization.targets
            ):
                return authorization.to_dict()
        return None

    def kb_search(self, query: str) -> list[dict[str, Any]]:
        return self.kb.search(query=query)

    def status(self) -> dict[str, Any]:
        findings = self.store.list_findings()
        runs = self.store.list_runs(10)
        return {
            "module": "STANLEY CYBER",
            "version": VERSION,
            "posture": posture(findings),
            "correlations": correlate(findings),
            "checks": len(self.registry.all()),
            "recent_runs": [
                {k: r.get(k) for k in ("id", "check_id", "target", "status", "finished_at")}
                for r in runs
            ],
            "authorizations_active": sum(
                1
                for a in self.store.list_authorizations()
                if a.revoked_at is None and a.valid_until > utc_now()
            ),
        }

    def report(self, run_id: str | None = None) -> dict[str, Any]:
        from stanley.cyber.reports import build_report

        runs = [r for r in [self.get_run(run_id)] if r] if run_id else self.list_runs(limit=50)
        if run_id and not runs:
            raise CyberError(f"Ejecución desconocida: {run_id}")
        ids = {fid for r in runs for fid in r.get("findings", [])}
        findings = [f for f in self.store.list_findings() if not run_id or f["id"] in ids]
        return build_report(
            runs, prioritize(findings), self.analyst.explain(findings), correlate(findings)
        )


def _digest(params: dict[str, Any]) -> str:
    canonical = json.dumps(params, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]
