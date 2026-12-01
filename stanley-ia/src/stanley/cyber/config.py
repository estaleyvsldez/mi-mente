"""Configuración de STANLEY CYBER: sus datos viven en ``STANLEY_HOME/cyber/``."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from stanley.kernel import Settings
from stanley.kernel.fs import secure_dir


@dataclass(frozen=True)
class CyberSettings:
    kernel: Settings
    max_authorization_days: int = 30
    confirmation_ttl_seconds: int = 600
    command_timeout_seconds: float = 20.0
    tcp_timeout_seconds: float = 0.5
    http_timeout_seconds: float = 5.0
    max_files_scanned: int = 20_000
    max_log_bytes: int = 50 * 1024 * 1024

    @property
    def home(self) -> Path:
        return self.kernel.home / "cyber"

    @property
    def db_path(self) -> Path:
        return self.home / "cyber.db"

    @classmethod
    def load(cls, kernel: Settings | None = None) -> CyberSettings:
        settings = cls(kernel=kernel or Settings.load())
        settings.home.mkdir(parents=True, exist_ok=True)
        secure_dir(settings.home)
        return settings
