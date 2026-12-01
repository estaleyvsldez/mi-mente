from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from stanley.contracts import ModuleRegistry
from stanley.core import CoreEngine
from stanley.core.recovery import RetryPolicy
from stanley.kernel import AuditLog


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[CoreEngine]:
    """Motor CORE aislado: sin backend ni CYBER (solo herramientas integradas)."""
    core = CoreEngine(
        tmp_path / "core",
        ModuleRegistry(),
        audit=AuditLog(tmp_path / "audit.jsonl"),
        retry=RetryPolicy(max_attempts=3, base_delay_s=0, mission_budget_s=30),
        sleep=lambda _: None,
    )
    yield core
    core.close()
