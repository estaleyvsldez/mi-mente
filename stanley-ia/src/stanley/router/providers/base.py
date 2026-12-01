"""Base de los adaptadores: interfaz, petición HTTP común y clasificación de errores.

Cada adaptador traduce entre el formato de STANLEY y la API **oficial** de su proveedor. Para
añadir un proveedor compatible con una API existente basta con configurarlo (``kind`` +
``base_url``); para una API nueva, se escribe un adaptador y se registra con
:func:`register_adapter_kind`, sin tocar el núcleo del router.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from stanley.router.config import ProviderConfig
from stanley.router.models import ErrorKind, ProviderError, ProviderRequest, ProviderResponse
from stanley.router.secrets import Secret, scrub
from stanley.router.transport import HttpResult, HttpTransport, TransportError


@dataclass(frozen=True)
class DiscoveredModel:
    """Modelo tal como lo informa la API del proveedor (solo datos reales)."""

    model_id: str
    name: str = ""
    context_window: int | None = None
    max_output_tokens: int | None = None
    input_modalities: list[str] = field(default_factory=list)
    output_modalities: list[str] = field(default_factory=list)
    capabilities: list[str] = field(default_factory=list)
    input_per_mtok: float | None = None
    output_per_mtok: float | None = None
    usable_for_chat: bool = True


@dataclass(frozen=True)
class HealthResult:
    ok: bool
    latency_ms: float
    detail: str
    error: ProviderError | None = None


@runtime_checkable
class ProviderAdapter(Protocol):
    name: str
    config: ProviderConfig

    def list_models(self) -> list[DiscoveredModel]: ...
    def complete(self, request: ProviderRequest) -> ProviderResponse: ...
    def health(self) -> HealthResult: ...
    def embed(self, model_id: str, texts: list[str]) -> tuple[list[list[float]], int | None]: ...


AdapterFactory = Callable[[str, ProviderConfig, Secret | None, HttpTransport], ProviderAdapter]
ADAPTER_KINDS: dict[str, AdapterFactory] = {}


def register_adapter_kind(kind: str, factory: AdapterFactory) -> None:
    ADAPTER_KINDS[kind] = factory


_RETRYABLE_STATUS = {500, 502, 504, 520, 522, 524, 529}
_QUOTA_WORDS = ("insufficient_quota", "quota", "credit", "balance", "billing", "per day", "perday")


def _error_text(result: HttpResult) -> str:
    try:
        data = result.json()
    except (ValueError, UnicodeDecodeError):
        return result.body[:300].decode("utf-8", "replace")
    if isinstance(data, dict):
        err = data.get("error", data)
        if isinstance(err, dict):
            parts = [str(err.get(k, "")) for k in ("type", "code", "status", "message")]
            return " · ".join(p for p in parts if p)[:500]
        return str(err)[:500]
    return str(data)[:500]


def retry_after(headers: dict[str, str]) -> float | None:
    for name in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
        value = headers.get(name)
        if value:
            try:
                return float(value.rstrip("s"))
            except ValueError:
                continue
    return None


def classify(result: HttpResult, provider: str, model: str) -> ProviderError:
    """Clasifica una respuesta HTTP de error según los códigos documentados por los proveedores."""
    text = scrub(_error_text(result))
    lower = text.lower()
    status = result.status
    kind: ErrorKind
    if status in {401, 403} or "api_key_invalid" in lower or "api key not valid" in lower:
        kind = ErrorKind.AUTH
    elif status == 402 or (status == 429 and any(w in lower for w in _QUOTA_WORDS)):
        kind = ErrorKind.QUOTA_EXHAUSTED
    elif status == 429:
        kind = ErrorKind.RATE_LIMIT
    elif status == 404 or "model_not_found" in lower or "does not exist" in lower:
        kind = ErrorKind.MODEL_NOT_FOUND
    elif status == 413 or "context_length" in lower or "maximum context" in lower:
        kind = ErrorKind.CONTEXT_TOO_LONG
    elif status == 408:
        kind = ErrorKind.TIMEOUT
    elif status == 503:
        kind = ErrorKind.PROVIDER_DOWN
    elif status in _RETRYABLE_STATUS or status >= 500:
        kind = ErrorKind.TEMPORARY
    else:
        kind = ErrorKind.BAD_REQUEST
    return ProviderError(
        kind,
        f"HTTP {status}: {text}" if text else f"HTTP {status}",
        provider=provider,
        model=model,
        status=status,
        retry_after_s=retry_after(result.headers),
    )


class HttpAdapter:
    """Lógica común: credencial, URL, envío y conversión de errores de transporte."""

    auth_required = True

    def __init__(
        self, name: str, config: ProviderConfig, secret: Secret | None, transport: HttpTransport
    ) -> None:
        self.name = name
        self.config = config
        self._secret = secret
        self._transport = transport

    def _auth_headers(self, secret: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {secret}"}

    def _headers(self) -> dict[str, str]:
        if self._secret is None:
            if self.auth_required:
                raise ProviderError(
                    ErrorKind.NOT_CONFIGURED,
                    f"Falta la clave: define la variable {self.config.api_key_env}",
                    provider=self.name,
                )
            return {}
        return self._auth_headers(self._secret.reveal())

    def _send(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        model: str = "",
        timeout_s: float | None = None,
    ) -> HttpResult:
        headers = self._headers()
        try:
            result = self._transport.request(
                method,
                f"{self.config.base_url}{path}",
                headers=headers,
                body=body,
                timeout_s=timeout_s or self.config.timeout_s,
            )
        except TransportError as exc:
            kind = ErrorKind.TIMEOUT if exc.kind == "timeout" else ErrorKind.PROVIDER_DOWN
            raise ProviderError(kind, scrub(str(exc)), provider=self.name, model=model) from exc
        if result.status >= 400:
            raise classify(result, self.name, model)
        return result

    def _json(self, result: HttpResult, model: str = "") -> dict[str, Any]:
        try:
            data = result.json()
        except (ValueError, UnicodeDecodeError) as exc:
            raise self.incompatible("La respuesta no es JSON", model) from exc
        if not isinstance(data, dict):
            raise self.incompatible("La respuesta no es un objeto JSON", model)
        return data

    def embed(self, model_id: str, texts: list[str]) -> tuple[list[list[float]], int | None]:
        """Vectores de un modelo de embeddings. Por defecto: el proveedor no los ofrece."""
        raise ProviderError(
            ErrorKind.BAD_REQUEST,
            f"{self.name} no ofrece una API de embeddings en STANLEY",
            provider=self.name,
            model=model_id,
        )

    def vectors(self, items: Any, model: str) -> list[list[float]]:
        if not isinstance(items, list) or not all(
            isinstance(v, list) and all(isinstance(x, int | float) for x in v) for v in items
        ):
            raise self.incompatible("La respuesta no contiene vectores numéricos", model)
        return [[float(x) for x in v] for v in items]

    def incompatible(self, message: str, model: str = "") -> ProviderError:
        return ProviderError(
            ErrorKind.INCOMPATIBLE_RESPONSE, message, provider=self.name, model=model
        )

    def health(self) -> HealthResult:
        """Comprobación sin consumo de tokens: listar modelos (endpoint gratuito)."""
        start = time.perf_counter()
        try:
            models = self.list_models()
        except ProviderError as exc:
            return HealthResult(False, (time.perf_counter() - start) * 1000, str(exc), exc)
        elapsed = (time.perf_counter() - start) * 1000
        return HealthResult(True, elapsed, f"{len(models)} modelos listados")

    def list_models(self) -> list[DiscoveredModel]:  # pragma: no cover - lo define cada adaptador
        raise NotImplementedError


def text_or_none(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value)[:200]


def int_or_none(value: Any) -> int | None:
    return int(value) if isinstance(value, int | float) and value > 0 else None
