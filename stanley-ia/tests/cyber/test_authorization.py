from __future__ import annotations

import socket
from datetime import timedelta
from typing import Any

import pytest

from stanley.cyber import CyberService
from stanley.cyber.authorization import AuthorizationError
from stanley.cyber.models import AuthorizationBasis, OperationClass
from tests.cyber.conftest import authorize

P_LOCAL, ACTIVE = OperationClass.PASSIVE_LOCAL, OperationClass.ACTIVE


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"acknowledgement": "corto"}, "declaración"),
        ({"days": 31}, "vigencia"),
        ({"targets": ["host:8.8.8.8"]}, "públicos"),
        ({"basis": AuthorizationBasis.WRITTEN_AUTHORIZATION}, "referencia"),
        ({"operations": [OperationClass.INTRUSIVE]}, "intrusivas"),
        ({"targets": ["cidr:10.0.0.0/8"]}, "demasiado grande"),
        ({"max_ports": 500}, "Límites"),
    ],
)
def test_authorization_validation(
    service: CyberService, kwargs: dict[str, Any], message: str
) -> None:
    params: dict[str, Any] = {"targets": ["local"], "operations": [P_LOCAL], **kwargs}
    targets, operations = params.pop("targets"), params.pop("operations")
    with pytest.raises(AuthorizationError, match=message):
        authorize(service, targets, operations, **params)


def test_public_target_allowed_with_reference(service: CyberService) -> None:
    auth = authorize(
        service,
        ["host:8.8.8.8"],
        [ACTIVE],
        basis=AuthorizationBasis.WRITTEN_AUTHORIZATION,
        reference="Contrato 2026-11 firmado",
    )
    assert auth.targets == ("host:8.8.8.8",)


def test_tampered_authorization_is_rejected(service: CyberService) -> None:
    auth = authorize(service, ["host:127.0.0.1"], [P_LOCAL])
    data = auth.to_dict()
    data["targets"] = ["cidr:192.168.0.0/24"]  # alguien amplía el alcance a mano
    service.store._db.put("cyber.authorizations", auth.id, data)
    with pytest.raises(AuthorizationError, match="alterada"):
        service.authorizations.get(auth.id)


def test_scope_operation_expiry_and_revocation(
    service: CyberService, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth = authorize(service, ["local"], [P_LOCAL])
    run = service.run_check("tcp_ports", "host:127.0.0.1", auth.id, actor="t")
    assert run["status"] == "denied"
    assert "fuera del alcance" in run["error"] or "no permitida" in run["error"]
    from stanley.cyber import authorization as module

    real_now = module.utc_now
    monkeypatch.setattr(module, "utc_now", lambda: real_now() + timedelta(days=2))
    assert (
        "vigente"
        in service.run_check("stanley_config_review", "local", auth.id, actor="t")["error"]
    )
    monkeypatch.undo()
    service.authorizations.revoke(auth.id, "t")
    assert (
        "revocada"
        in service.run_check("stanley_config_review", "local", auth.id, actor="t")["error"]
    )


@pytest.fixture
def listener() -> Any:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    yield sock.getsockname()[1]
    sock.close()


def test_active_operation_needs_single_use_human_confirmation(
    service: CyberService, listener: int
) -> None:
    auth = authorize(service, ["host:127.0.0.1"], [ACTIVE])
    params = {"ports": [listener]}
    first = service.run_check("tcp_ports", "host:127.0.0.1", auth.id, actor="t", params=params)
    assert first["status"] == "confirmation_required"
    assert first["actions"] == []  # no se ha tocado la red
    conf = first["confirmation"]["id"]
    with pytest.raises(AuthorizationError, match="persona"):
        service.confirm(conf, "ai")
    service.confirm(conf, "Stanley")
    done = service.run_check(
        "tcp_ports", "host:127.0.0.1", auth.id, actor="t", params=params, confirmation_id=conf
    )
    assert done["status"] == "completed"
    assert done["inventory"]["open"] == [listener]
    again = service.run_check("tcp_ports", "host:127.0.0.1", auth.id, actor="t", params=params)
    assert again["status"] == "confirmation_required"


def test_confirmation_is_bound_to_exact_parameters(service: CyberService, listener: int) -> None:
    auth = authorize(service, ["host:127.0.0.1"], [ACTIVE])
    first = service.run_check(
        "tcp_ports", "host:127.0.0.1", auth.id, actor="t", params={"ports": [listener]}
    )
    service.confirm(first["confirmation"]["id"], "Stanley")
    other = service.run_check(
        "tcp_ports",
        "host:127.0.0.1",
        auth.id,
        actor="t",
        params={"ports": [22, 23]},
        confirmation_id=first["confirmation"]["id"],
    )
    assert other["status"] == "denied"
    assert "no corresponde" in other["error"]


def test_ai_actor_requires_human_confirmation_too(service: CyberService, listener: int) -> None:
    auth = authorize(service, ["host:127.0.0.1"], [ACTIVE])
    params = {"ports": [listener]}
    asked = service.run_check("tcp_ports", "host:127.0.0.1", auth.id, actor="ai", params=params)
    assert asked["status"] == "confirmation_required"
    service.confirm(asked["confirmation"]["id"], "Stanley")
    done = service.run_check(
        "tcp_ports",
        "host:127.0.0.1",
        auth.id,
        actor="ai",
        params=params,
        confirmation_id=asked["confirmation"]["id"],
    )
    assert done["status"] == "completed"


def test_forbidden_actions_registered_in_kernel(service: CyberService) -> None:
    from stanley.kernel import Level

    forbidden = [
        a for a in service.authorizations.policy.actions() if a.name.startswith("cyber.forbidden.")
    ]
    assert {a.level for a in forbidden} == {Level.FORBIDDEN}
    assert len(forbidden) == 8
