"""Tipos comunes de STANLEY MODEL ROUTER.

Todo dato sobre un modelo (capacidades, contexto, precio, límites, velocidad) lleva su **origen**:
``proveedor`` (lo informa la API oficial del proveedor), ``usuario`` (configuración del usuario,
con fuente) o ``medido`` (observado por STANLEY en llamadas reales). Lo desconocido se queda en
``None``: no se inventan precios, límites ni capacidades.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CAPABILITIES = frozenset(
    {
        "general",
        "programming",
        "analysis",
        "research",
        "reasoning",
        "writing",
        "math",
        "trading",
        "cybersecurity",
        "vision",
        "tools",
        "json",
    }
)
Source = Literal["proveedor", "usuario", "medido"]
ModelStatus = Literal["unknown", "available", "unavailable", "retired"]


class ErrorKind(StrEnum):
    RATE_LIMIT = "rate_limit"
    QUOTA_EXHAUSTED = "quota_exhausted"
    AUTH = "auth"
    TEMPORARY = "temporary"
    PROVIDER_DOWN = "provider_down"
    TIMEOUT = "timeout"
    MODEL_NOT_FOUND = "model_not_found"  # modelo inexistente o descontinuado
    INCOMPATIBLE_RESPONSE = "incompatible_response"
    CONTEXT_TOO_LONG = "context_too_long"
    BAD_REQUEST = "bad_request"
    NOT_CONFIGURED = "not_configured"


ERROR_LABELS = {
    ErrorKind.RATE_LIMIT: "límite de peticiones",
    ErrorKind.QUOTA_EXHAUSTED: "cuota o saldo agotado",
    ErrorKind.AUTH: "error de autenticación",
    ErrorKind.TEMPORARY: "error temporal del proveedor",
    ErrorKind.PROVIDER_DOWN: "proveedor caído o inalcanzable",
    ErrorKind.TIMEOUT: "tiempo de espera agotado",
    ErrorKind.MODEL_NOT_FOUND: "modelo inexistente o descontinuado",
    ErrorKind.INCOMPATIBLE_RESPONSE: "respuesta incompatible",
    ErrorKind.CONTEXT_TOO_LONG: "el contexto no cabe en el modelo",
    ErrorKind.BAD_REQUEST: "petición rechazada por el proveedor",
    ErrorKind.NOT_CONFIGURED: "proveedor no configurado",
}


class ProviderError(Exception):
    """Error de un proveedor, ya clasificado. El mensaje nunca contiene credenciales."""

    def __init__(
        self,
        kind: ErrorKind,
        message: str,
        *,
        provider: str = "",
        model: str = "",
        status: int | None = None,
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.provider = provider
        self.model = model
        self.status = status
        self.retry_after_s = retry_after_s

    def describe(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "label": ERROR_LABELS[self.kind],
            "provider": self.provider,
            "model": self.model,
            "status": self.status,
            "retry_after_s": self.retry_after_s,
            "message": str(self)[:300],
        }


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class ProviderRequest:
    model_id: str
    messages: list[ChatMessage]
    max_tokens: int = 1024
    temperature: float | None = None
    json_mode: bool = False


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    model_id: str
    input_tokens: int | None
    output_tokens: int | None
    finish_reason: str = ""
    latency_ms: float = 0.0
    reported_cost_usd: float | None = None
    rate_limit: dict[str, str] = field(default_factory=dict)


class Pricing(BaseModel):
    """Precio en USD por millón de tokens, con su origen y fecha."""

    model_config = ConfigDict(extra="forbid")
    input_per_mtok: float = Field(ge=0)
    output_per_mtok: float = Field(ge=0)
    source: Source
    reference: str = Field(default="", max_length=300)
    verified_at: str | None = None


class Limits(BaseModel):
    """Límites conocidos (nunca supuestos). ``None`` = desconocido."""

    model_config = ConfigDict(extra="forbid")
    requests_per_minute: int | None = Field(default=None, ge=1)
    requests_per_day: int | None = Field(default=None, ge=1)
    tokens_per_minute: int | None = Field(default=None, ge=1)
    source: Source | None = None
    reference: str = Field(default="", max_length=300)


class ModelInfo(BaseModel):
    """Entrada del Model Registry."""

    model_config = ConfigDict(extra="forbid")
    key: str  # "<proveedor>/<id oficial>"
    name: str
    provider: str
    model_id: str
    capabilities: dict[str, Source] = Field(default_factory=dict)
    context_window: int | None = None
    context_source: Source | None = None
    max_output_tokens: int | None = None
    input_modalities: list[str] = Field(default_factory=list)
    output_modalities: list[str] = Field(default_factory=list)
    status: ModelStatus = "unknown"
    pricing: Pricing | None = None
    free: bool | None = None
    free_source: str = ""
    local: bool = False
    limits: Limits = Field(default_factory=Limits)
    quality: int | None = Field(default=None, ge=1, le=5)  # declarada por el usuario
    avg_latency_ms: float | None = None  # medida
    output_tokens_per_s: float | None = None  # medida
    calls: int = 0
    successes: int = 0
    discovered_from: str = ""
    last_verified: str | None = None
    notes: str = ""

    @property
    def success_rate(self) -> float | None:
        return self.successes / self.calls if self.calls >= 3 else None


def model_key(provider: str, model_id: str) -> str:
    return f"{provider}/{model_id}"
