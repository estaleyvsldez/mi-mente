from __future__ import annotations

import itertools
from datetime import timedelta

import pytest

from stanley.kernel import (
    Action,
    ActionRequest,
    ApprovalRequired,
    AuditLog,
    Level,
    Outcome,
    PermissionDenied,
    PermissionGuard,
    PermissionPolicy,
)
from stanley.kernel.ids import utc_now


def req(action: str, target: str | None = None, *, untrusted: bool = False) -> ActionRequest:
    return ActionRequest(action=action, actor="test", target=target, untrusted_origin=untrusted)


def test_unknown_action_is_denied(policy: PermissionPolicy) -> None:
    decision = policy.authorize(req("no.existe"))
    assert decision.outcome is Outcome.DENY
    assert "desconocida" in decision.reason


@pytest.mark.parametrize("name", ["code.read", "code.analyze", "workspace.write"])
def test_n0_n1_are_automatic(policy: PermissionPolicy, name: str) -> None:
    assert policy.authorize(req(name)).allowed


def test_forbidden_never_allowed_and_not_approvable(policy: PermissionPolicy) -> None:
    assert policy.authorize(req("fs.delete.bulk")).outcome is Outcome.DENY
    with pytest.raises(PermissionDenied):
        policy.grant("fs.delete.bulk", "stanley", target="/")


def test_n2_requires_approval_and_standing_grant_works(policy: PermissionPolicy) -> None:
    assert policy.authorize(req("deps.install", "pytest")).outcome is Outcome.NEEDS_APPROVAL
    policy.grant("deps.install", "stanley", single_use=False, ttl=None)
    assert policy.authorize(req("deps.install", "pytest")).allowed
    assert policy.authorize(req("deps.install", "ruff")).allowed  # permanente, sin objetivo


def test_n2_single_use_is_consumed(policy: PermissionPolicy) -> None:
    policy.grant("deps.install", "stanley", target="pytest")
    assert policy.authorize(req("deps.install", "pytest")).allowed
    assert policy.authorize(req("deps.install", "pytest")).outcome is Outcome.NEEDS_APPROVAL


def test_n2_untrusted_origin_ignores_standing_grant(policy: PermissionPolicy) -> None:
    policy.grant("deps.install", "stanley", single_use=False, ttl=None)
    decision = policy.authorize(req("deps.install", "pytest", untrusted=True))
    assert decision.outcome is Outcome.NEEDS_APPROVAL
    policy.grant("deps.install", "stanley", target="pytest")
    assert policy.authorize(req("deps.install", "pytest", untrusted=True)).allowed


def test_n3_rejects_weak_approvals(policy: PermissionPolicy) -> None:
    with pytest.raises(PermissionDenied):
        policy.grant("git.push", "stanley", target="origin/main")  # sin segundo factor
    with pytest.raises(PermissionDenied):
        policy.grant("git.push", "stanley", second_factor=True)  # sin objetivo
    with pytest.raises(PermissionDenied):
        policy.grant("git.push", "stanley", target="o/m", second_factor=True, single_use=False)
    with pytest.raises(PermissionDenied):
        policy.grant("git.push", "stanley", target="o/m", second_factor=True, ttl=None)


def test_n3_valid_approval_is_exact_and_single_use(policy: PermissionPolicy) -> None:
    policy.grant("git.push", "stanley", target="origin/feature", second_factor=True)
    assert policy.authorize(req("git.push", "origin/main")).outcome is Outcome.NEEDS_APPROVAL
    assert policy.authorize(req("git.push", "origin/feature")).allowed
    assert policy.authorize(req("git.push", "origin/feature")).outcome is Outcome.NEEDS_APPROVAL


def test_expired_approval_is_ignored(policy: PermissionPolicy) -> None:
    policy.grant("deps.install", "stanley", target="x", ttl=timedelta(seconds=1))
    later = utc_now() + timedelta(seconds=5)
    assert policy.authorize(req("deps.install", "x"), now=later).outcome is Outcome.NEEDS_APPROVAL


def test_revoke(policy: PermissionPolicy) -> None:
    approval = policy.grant("deps.install", "stanley", single_use=False, ttl=None)
    assert policy.revoke(approval.id)
    assert policy.authorize(req("deps.install", "x")).outcome is Outcome.NEEDS_APPROVAL


def test_kill_switch_only_allows_n0(policy: PermissionPolicy) -> None:
    policy.grant("deps.install", "stanley", single_use=False, ttl=None)
    policy.freeze()
    assert policy.authorize(req("code.read")).allowed
    assert policy.authorize(req("workspace.write")).outcome is Outcome.DENY
    assert policy.authorize(req("deps.install", "x")).outcome is Outcome.DENY
    policy.unfreeze()
    assert policy.authorize(req("workspace.write")).allowed


def test_action_level_cannot_be_changed(policy: PermissionPolicy) -> None:
    with pytest.raises(PermissionDenied):
        policy.register(Action("git.push", Level.N1, "intento de rebajar"))
    policy.register(Action("git.push", Level.N3, "mismo nivel: permitido"))


def test_exhaustive_truth_table_n3_never_without_valid_approval() -> None:
    """Recorre todas las combinaciones de aprobación y petición (proyecto P2 del pensum).

    Propiedad: una acción N3 solo se permite si existe una aprobación de un solo uso, del mismo
    objetivo, con segundo factor y sin caducar, y la política no está congelada.
    """
    target = "origin/feature"
    for has_grant, same_target, second_factor, expired, untrusted, frozen in itertools.product(
        [False, True], repeat=6
    ):
        policy = PermissionPolicy.with_defaults()
        if has_grant:
            # Se inserta directamente para poder probar también aprobaciones "débiles".
            approval = policy.grant("git.push", "t", target=target, second_factor=True)
            policy.revoke(approval.id)
            weak = approval.__class__(
                id=approval.id,
                action="git.push",
                target=target if same_target else "otro/destino",
                granted_by="t",
                granted_at=approval.granted_at,
                expires_at=approval.granted_at + (timedelta(0) if expired else timedelta(hours=1)),
                single_use=True,
                second_factor=second_factor,
            )
            policy._approvals[weak.id] = weak
        if frozen:
            policy.freeze()
        decision = policy.authorize(req("git.push", target, untrusted=untrusted))
        expected = has_grant and same_target and second_factor and not expired and not frozen
        assert decision.allowed is expected, (
            has_grant,
            same_target,
            second_factor,
            expired,
            untrusted,
            frozen,
        )


def test_guard_audits_every_decision_and_require_raises(
    policy: PermissionPolicy, audit: AuditLog
) -> None:
    guard = PermissionGuard(policy, audit)
    guard.require(req("code.read"))
    with pytest.raises(ApprovalRequired):
        guard.require(req("git.push", "origin/main"))
    with pytest.raises(PermissionDenied):
        guard.require(req("system.disable_security"))
    events = [r.data["outcome"] for r in audit.records()]
    assert events == ["allow", "needs_approval", "deny"]
    assert audit.verify().ok
