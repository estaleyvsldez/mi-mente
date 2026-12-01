from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from stanley.cyber import CyberService
from stanley.cyber.models import Authorization, AuthorizationBasis, OperationClass
from stanley.kernel import Settings

ACK = "Declaro que estos objetivos son míos (pruebas automáticas)."


@pytest.fixture
def service(tmp_path: Path) -> Iterator[CyberService]:
    svc = CyberService.open(Settings(home=tmp_path / "home"))
    yield svc
    svc.close()


def authorize(
    svc: CyberService, targets: list[str], operations: list[OperationClass], **kwargs: Any
) -> Authorization:
    return svc.authorizations.create(
        title=kwargs.pop("title", "Pruebas"),
        basis=kwargs.pop("basis", AuthorizationBasis.OWN_ASSET),
        authorized_by="tester",
        targets=targets,
        operations=operations,
        days=kwargs.pop("days", 1),
        acknowledgement=kwargs.pop("acknowledgement", ACK),
        **kwargs,
    )


def titles(svc: CyberService, run: dict[str, Any]) -> list[str]:
    return sorted(svc.store.get_finding(f)["title"] for f in run["findings"])  # type: ignore[index]
