"""Configuración del backend.

Se construye sobre :class:`stanley.kernel.Settings` (mismo ``STANLEY_HOME``) y lee variables de
entorno ``STANLEY_*`` (que pueden venir de ``.env``). Ningún valor de esta configuración se expone
por la API salvo los marcados como públicos en :meth:`BackendSettings.public_view`.
"""

from __future__ import annotations

import ipaddress
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from stanley.kernel import ConfigError, Settings
from stanley.security.auth import MIN_SCRYPT_N, SCRYPT_N, AuthPolicy
from stanley.security.secrets import SENSITIVE_NAME

API_VERSION = "v1"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _int(environ: Mapping[str, str], key: str, default: int, minimum: int, maximum: int) -> int:
    raw = environ.get(key)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{key} debe ser un entero (recibido {raw!r})") from None
    if not minimum <= value <= maximum:
        raise ConfigError(f"{key} debe estar entre {minimum} y {maximum}")
    return value


def _origins(raw: str) -> tuple[str, ...]:
    origins = tuple(o.strip().rstrip("/") for o in raw.split(",") if o.strip())
    for origin in origins:
        if origin == "*":
            raise ConfigError("STANLEY_CORS_ORIGINS no admite '*': enumera los orígenes permitidos")
        if not origin.startswith(("http://", "https://")):
            raise ConfigError(f"Origen CORS inválido: {origin!r} (debe empezar por http(s)://)")
    return origins


def is_loopback(host: str) -> bool:
    if host in LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class BackendSettings:
    kernel: Settings
    database_url: str
    host: str = "127.0.0.1"
    port: int = 8765
    cors_origins: tuple[str, ...] = ()
    rate_limit_per_minute: int = 120
    max_body_bytes: int = 1_048_576
    api_token: str | None = field(default=None, repr=False)
    auto_migrate: bool = True
    auth: AuthPolicy = field(default_factory=AuthPolicy)
    # Variables STANLEY_* sensibles de la MISMA fuente que esta configuración (para el Secrets
    # Manager: ocultarlas en cualquier salida). Nunca se muestran ni se comparan.
    sensitive_env: Mapping[str, str] = field(
        default_factory=dict, repr=False, compare=False, hash=False
    )

    @classmethod
    def load(cls, env: Mapping[str, str] | None = None) -> BackendSettings:
        environ = os.environ if env is None else env
        kernel = Settings.load(environ)
        default_db = f"sqlite:///{(kernel.home / 'stanley-backend.db').as_posix()}"
        settings = cls(
            kernel=kernel,
            database_url=environ.get("STANLEY_DATABASE_URL") or default_db,
            host=environ.get("STANLEY_API_HOST") or "127.0.0.1",
            port=_int(environ, "STANLEY_API_PORT", 8765, 1, 65535),
            cors_origins=_origins(environ.get("STANLEY_CORS_ORIGINS", "")),
            rate_limit_per_minute=_int(environ, "STANLEY_RATE_LIMIT_PER_MINUTE", 120, 1, 100_000),
            max_body_bytes=_int(environ, "STANLEY_MAX_BODY_BYTES", 1_048_576, 1024, 50_000_000),
            api_token=environ.get("STANLEY_API_TOKEN") or None,
            auto_migrate=environ.get("STANLEY_AUTO_MIGRATE", "1") not in {"0", "false", "no"},
            sensitive_env={
                k: v
                for k, v in environ.items()
                if k.startswith("STANLEY_") and SENSITIVE_NAME.search(k)
            },
            auth=AuthPolicy(
                session_hours=_int(environ, "STANLEY_SESSION_HOURS", 12, 1, 168),
                idle_minutes=_int(environ, "STANLEY_SESSION_IDLE_MINUTES", 60, 1, 1440),
                max_failed=_int(environ, "STANLEY_LOGIN_MAX_FAILED", 5, 1, 20),
                lockout_minutes=_int(environ, "STANLEY_LOGIN_LOCKOUT_MINUTES", 15, 1, 1440),
                scrypt_n=_int(environ, "STANLEY_SCRYPT_N", SCRYPT_N, MIN_SCRYPT_N, 2**20),
            ),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if not is_loopback(self.host) and not self.api_token:
            raise ConfigError(
                f"El backend escucharía en {self.host!r} (accesible desde la red) sin "
                "STANLEY_API_TOKEN. Define un token o usa 127.0.0.1."
            )
        if self.api_token is not None and len(self.api_token) < 24:
            raise ConfigError("STANLEY_API_TOKEN debe tener al menos 24 caracteres")
        if self.auth.scrypt_n & (self.auth.scrypt_n - 1):
            raise ConfigError("STANLEY_SCRYPT_N debe ser una potencia de 2")
        if not self.database_url.startswith(("sqlite", "postgresql")):
            raise ConfigError("STANLEY_DATABASE_URL debe ser sqlite:// o postgresql://")

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def sqlite_path(self) -> Path | None:
        if not self.is_sqlite or self.database_url in {"sqlite://", "sqlite:///:memory:"}:
            return None
        return Path(self.database_url.split(":///", 1)[1])

    def public_view(self) -> dict[str, object]:
        """Lo único de la configuración que la API puede mostrar (sin rutas ni secretos)."""
        return {
            "api_version": API_VERSION,
            "database_engine": "sqlite" if self.is_sqlite else "postgresql",
            "auth_required": True,  # Bloque 12: sesión obligatoria en la API
            "bearer_required": self.api_token is not None,
            "rate_limit_per_minute": self.rate_limit_per_minute,
            "cors_origins": list(self.cors_origins),
        }
