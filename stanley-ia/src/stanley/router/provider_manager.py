"""Provider Manager: crea y administra los adaptadores de los proveedores autorizados.

Un proveedor solo se usa si está **habilitado** en la configuración y, salvo que sea local,
tiene su clave en la variable de entorno indicada. Los adaptadores se crean por tipo
(``ADAPTER_KINDS``), así que un proveedor nuevo compatible con una API existente se añade solo
con configuración.
"""

from __future__ import annotations

from typing import Any

from stanley.router.config import ConfigManager, ProviderConfig
from stanley.router.models import ErrorKind, ProviderError
from stanley.router.providers import ADAPTER_KINDS, ProviderAdapter
from stanley.router.secrets import CredentialStore
from stanley.router.transport import HttpTransport


class ProviderManager:
    def __init__(
        self, config: ConfigManager, credentials: CredentialStore, transport: HttpTransport
    ) -> None:
        self._config = config
        self.credentials = credentials
        self._transport = transport

    def config_of(self, name: str) -> ProviderConfig:
        provider = self._config.config.providers.get(name)
        if provider is None:
            raise ProviderError(ErrorKind.NOT_CONFIGURED, f"Proveedor desconocido: {name}")
        return provider

    def unusable_reason(self, name: str) -> str | None:
        provider = self._config.config.providers.get(name)
        if provider is None:
            return "proveedor desconocido"
        if not provider.enabled:
            return "proveedor deshabilitado en la configuración"
        if provider.kind not in ADAPTER_KINDS:
            return f"no hay adaptador para el tipo '{provider.kind}'"
        if not provider.local and not self.credentials.configured(provider.api_key_env):
            return f"falta la clave (variable {provider.api_key_env})"
        return None

    def adapter(self, name: str) -> ProviderAdapter:
        reason = self.unusable_reason(name)
        if reason:
            raise ProviderError(ErrorKind.NOT_CONFIGURED, reason, provider=name)
        provider = self.config_of(name)
        secret = None if provider.local else self.credentials.get(provider.api_key_env)
        return ADAPTER_KINDS[provider.kind](name, provider, secret, self._transport)

    def names(self) -> list[str]:
        return sorted(self._config.config.providers)

    def usable(self) -> list[str]:
        return [n for n in self.names() if self.unusable_reason(n) is None]

    def describe(self) -> list[dict[str, Any]]:
        out = []
        for name in self.names():
            provider = self.config_of(name)
            out.append(
                {
                    "name": name,
                    "label": provider.label,
                    "kind": provider.kind,
                    "base_url": provider.base_url,
                    "enabled": provider.enabled,
                    "local": provider.local,
                    "api_key_env": provider.api_key_env,
                    "credential_configured": provider.local
                    or self.credentials.configured(provider.api_key_env),
                    "allow_sensitive": provider.allow_sensitive,
                    "terms_url": provider.terms_url,
                    "usable": self.unusable_reason(name) is None,
                    "reason": self.unusable_reason(name) or "",
                }
            )
        return out
