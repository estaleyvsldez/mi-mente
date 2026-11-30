"""Estado compartido de la aplicación (uno por proceso)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from stanley.backend.config import BackendSettings
from stanley.backend.db import Database
from stanley.contracts import ModuleRegistry
from stanley.kernel import AuditLog


@dataclass
class AppState:
    settings: BackendSettings
    db: Database
    audit: AuditLog
    modules: ModuleRegistry
    started_monotonic: float = field(default_factory=time.monotonic)

    @property
    def uptime_seconds(self) -> float:
        return time.monotonic() - self.started_monotonic
