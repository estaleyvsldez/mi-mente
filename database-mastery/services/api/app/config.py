"""Runtime configuration, read from environment variables (never hard-code secrets in production)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from psycopg.conninfo import conninfo_to_dict


@dataclass(frozen=True)
class Settings:
    platform_dsn: str = field(default_factory=lambda: os.getenv("DM_PLATFORM_DSN", "postgresql://dm:dm@127.0.0.1:54321/dm"))
    lab_admin_dsn: str = field(default_factory=lambda: os.getenv("DM_LAB_ADMIN_DSN", "postgresql://labadmin:labadmin@127.0.0.1:54322/postgres"))
    jwt_secret: str = field(default_factory=lambda: os.getenv("DM_JWT_SECRET", "dev-only-change-me-dev-only-change-me"))
    lab_secret: str = field(default_factory=lambda: os.getenv("DM_LAB_SECRET", "dev-only-lab-secret-change-me"))
    access_minutes: int = 15
    refresh_days: int = 30
    lab_statement_ms: int = 5000      # applied at connection start
    lab_watchdog_s: float = 6.0       # server-side cancel: works even if the player runs SET statement_timeout = 0
    lab_max_rows: int = 500
    lab_max_bytes: int = 1_000_000
    lab_max_sql: int = 10_000
    lab_idle_minutes: int = 30
    lab_rate_per_minute: int = 40
    cors_origins: tuple[str, ...] = field(default_factory=lambda: tuple(
        o for o in os.getenv("DM_CORS_ORIGINS", "http://localhost:8081,http://127.0.0.1:8081,http://localhost:8099").split(",") if o))

    @property
    def lab_host(self) -> str:
        return conninfo_to_dict(self.lab_admin_dsn).get("host", "127.0.0.1")

    @property
    def lab_port(self) -> int:
        return int(conninfo_to_dict(self.lab_admin_dsn).get("port", 5432))


settings = Settings()
