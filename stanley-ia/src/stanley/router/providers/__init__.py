"""Adaptadores de proveedores (APIs oficiales) y su registro por tipo."""

from stanley.router.providers.anthropic import AnthropicAdapter
from stanley.router.providers.base import (
    ADAPTER_KINDS,
    DiscoveredModel,
    HealthResult,
    ProviderAdapter,
    register_adapter_kind,
)
from stanley.router.providers.gemini import GeminiAdapter
from stanley.router.providers.ollama import OllamaAdapter
from stanley.router.providers.openai_compat import OpenAICompatibleAdapter

register_adapter_kind("openai_compatible", OpenAICompatibleAdapter)
register_adapter_kind("anthropic", AnthropicAdapter)
register_adapter_kind("gemini", GeminiAdapter)
register_adapter_kind("ollama", OllamaAdapter)

__all__ = [
    "ADAPTER_KINDS",
    "AnthropicAdapter",
    "DiscoveredModel",
    "GeminiAdapter",
    "HealthResult",
    "OllamaAdapter",
    "OpenAICompatibleAdapter",
    "ProviderAdapter",
    "register_adapter_kind",
]
