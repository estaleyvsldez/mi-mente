"""Provider Configuration Manager: preferencias del usuario sin tocar código.

Archivo ``STANLEY_HOME/router/router.json`` (permisos 0600), validado con Pydantic. Se crea con
todos los proveedores **deshabilitados**: ninguno se usa hasta que el usuario lo habilita y
define su variable de entorno con la clave. Se puede leer y cambiar con la API
(``/api/v1/router/config``) o editando el archivo.

La configuración **no admite claves**: solo el nombre de la variable de entorno. Tampoco admite
dos proveedores habilitados contra el mismo servicio (varias cuentas para eludir límites).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from stanley.kernel.fs import secure_dir, secure_file
from stanley.router.models import CAPABILITIES, Limits, Pricing
from stanley.router.secrets import ENV_NAME, scrub

NAME = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
AdapterKind = Literal["openai_compatible", "anthropic", "gemini", "ollama"]
Strategy = Literal["recommended", "specific", "cheapest", "fastest", "most_capable", "multi"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class ProviderConfig(Strict):
    enabled: bool = False
    kind: AdapterKind
    base_url: str = Field(max_length=200)
    api_key_env: str | None = None
    label: str = Field(default="", max_length=80)
    timeout_s: float = Field(default=60, gt=0, le=300)
    allow_sensitive: bool = False  # ¿se le puede enviar contexto marcado como sensible?
    max_tokens_field: Literal["max_tokens", "max_completion_tokens"] = "max_tokens"
    limits: Limits = Field(default_factory=Limits)
    terms_url: str = Field(default="", max_length=300)  # condiciones de uso / plan gratuito

    @field_validator("base_url")
    @classmethod
    def _url(cls, value: str) -> str:
        url = urlparse(value)
        if url.scheme not in {"https", "http"} or not url.hostname:
            raise ValueError("base_url debe ser una URL http(s)")
        if url.scheme == "http" and url.hostname not in LOCAL_HOSTS:
            raise ValueError("Solo se permite http sin cifrar para proveedores locales")
        if url.username or url.password or url.query:
            raise ValueError("base_url no puede llevar credenciales ni parámetros")
        return value.rstrip("/")

    @field_validator("api_key_env")
    @classmethod
    def _env(cls, value: str | None) -> str | None:
        if value is not None and not ENV_NAME.match(value):
            raise ValueError(
                "api_key_env es el NOMBRE de una variable de entorno STANLEY_* (p. ej. "
                "STANLEY_GROQ_API_KEY), nunca la clave"
            )
        return value

    @property
    def local(self) -> bool:
        return urlparse(self.base_url).hostname in LOCAL_HOSTS


class ModelOverride(Strict):
    """Datos que el usuario declara (con fuente) o modelos que registra a mano."""

    provider: str
    model_id: str = Field(min_length=1, max_length=200)
    name: str = Field(default="", max_length=120)
    capabilities: list[str] = Field(default_factory=list)
    quality: int | None = Field(default=None, ge=1, le=5)
    context_window: int | None = Field(default=None, ge=256)
    pricing: Pricing | None = None
    free: bool | None = None
    free_terms_url: str = Field(default="", max_length=300)
    limits: Limits | None = None
    disabled: bool = False

    @field_validator("capabilities")
    @classmethod
    def _caps(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - CAPABILITIES)
        if unknown:
            raise ValueError(
                f"Capacidades desconocidas: {unknown}. Válidas: {sorted(CAPABILITIES)}"
            )
        return value

    @model_validator(mode="after")
    def _free_needs_terms(self) -> ModelOverride:
        if self.free and not self.free_terms_url:
            raise ValueError("Para declarar un modelo gratuito indica free_terms_url (condiciones)")
        return self


class Weights(Strict):
    quality: float = Field(default=0.5, ge=0, le=1)
    speed: float = Field(default=0.25, ge=0, le=1)
    economy: float = Field(default=0.25, ge=0, le=1)


class Budget(Strict):
    daily_usd: float | None = Field(default=1.0, ge=0)
    monthly_usd: float | None = Field(default=10.0, ge=0)
    on_limit: Literal["stop", "ask"] = "stop"
    unknown_price: Literal["block", "allow"] = "block"


class FallbackConfig(Strict):
    enabled: bool = True
    strategy: Literal["compatible", "preferred_only"] = "compatible"
    max_retries_same_model: int = Field(default=1, ge=0, le=3)
    max_switches: int = Field(default=2, ge=0, le=5)
    max_wait_s: float = Field(default=10, ge=0, le=60)  # espera máxima ante un rate limit


class RouterConfig(Strict):
    version: int = 1
    providers: dict[str, ProviderConfig]
    models: list[ModelOverride] = Field(default_factory=list)
    preferred_models: list[str] = Field(default_factory=list)
    fallback_models: list[str] = Field(default_factory=list)
    weights: Weights = Field(default_factory=Weights)
    prefer_free: bool = False
    budget: Budget = Field(default_factory=Budget)
    fallback: FallbackConfig = Field(default_factory=FallbackConfig)
    max_output_tokens: int = Field(default=1024, ge=16, le=32_000)
    max_input_chars: int = Field(default=200_000, ge=1000, le=2_000_000)
    multi_max_models: int = Field(default=3, ge=2, le=4)

    @model_validator(mode="after")
    def _checks(self) -> RouterConfig:
        for name in self.providers:
            if not NAME.match(name):
                raise ValueError(f"Nombre de proveedor inválido: {name!r}")
        hosts: dict[str, str] = {}
        for name, provider in self.providers.items():
            if not provider.enabled:
                continue
            host = urlparse(provider.base_url).netloc
            if host in hosts:
                raise ValueError(
                    f"'{name}' y '{hosts[host]}' apuntan al mismo servicio ({host}). STANLEY no "
                    "admite varias cuentas del mismo proveedor (no se eluden límites)."
                )
            hosts[host] = name
        for override in self.models:
            if override.provider not in self.providers:
                raise ValueError(f"Modelo para un proveedor inexistente: {override.provider}")
        return self


def default_config() -> RouterConfig:
    """Proveedores con sus URL oficiales, todos deshabilitados y sin modelos inventados."""

    def p(kind: AdapterKind, url: str, env: str | None, label: str, **kw: object) -> ProviderConfig:
        return ProviderConfig.model_validate(
            {"kind": kind, "base_url": url, "api_key_env": env, "label": label, **kw}
        )

    return RouterConfig(
        providers={
            "openai": p(
                "openai_compatible",
                "https://api.openai.com/v1",
                "STANLEY_OPENAI_API_KEY",
                "OpenAI",
                max_tokens_field="max_completion_tokens",
            ),
            "anthropic": p(
                "anthropic",
                "https://api.anthropic.com/v1",
                "STANLEY_ANTHROPIC_API_KEY",
                "Anthropic",
            ),
            "gemini": p(
                "gemini",
                "https://generativelanguage.googleapis.com/v1beta",
                "STANLEY_GEMINI_API_KEY",
                "Google Gemini",
            ),
            "deepseek": p(
                "openai_compatible",
                "https://api.deepseek.com",
                "STANLEY_DEEPSEEK_API_KEY",
                "DeepSeek",
            ),
            "groq": p(
                "openai_compatible",
                "https://api.groq.com/openai/v1",
                "STANLEY_GROQ_API_KEY",
                "Groq",
            ),
            "openrouter": p(
                "openai_compatible",
                "https://openrouter.ai/api/v1",
                "STANLEY_OPENROUTER_API_KEY",
                "OpenRouter",
            ),
            "ollama": p("ollama", "http://127.0.0.1:11434", None, "Ollama (local)"),
        }
    )


class ConfigManager:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        secure_dir(path.parent)
        if not path.exists():
            self.save(default_config())
        self.config = self.load()

    def load(self) -> RouterConfig:
        return RouterConfig.model_validate_json(self.path.read_text(encoding="utf-8"))

    def reload(self) -> RouterConfig:
        self.config = self.load()
        return self.config

    def save(self, config: RouterConfig) -> RouterConfig:
        text = json.dumps(config.model_dump(mode="json"), ensure_ascii=False, indent=2)
        if scrub(text) != text:
            raise ValueError("La configuración parece contener una clave de API: no se guarda")
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".router-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
        secure_file(Path(tmp))
        Path(tmp).replace(self.path)
        self.config = config
        return config

    def update(self, data: dict[str, object]) -> RouterConfig:
        """Sustituye la configuración completa por ``data`` (validada antes de escribir)."""
        return self.save(RouterConfig.model_validate(data))
