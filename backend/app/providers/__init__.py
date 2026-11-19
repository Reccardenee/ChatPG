from typing import Optional

from app.config import settings
from app.providers.base import Provider, ProviderError
from app.providers.resilient import ResilientProvider

PROVIDER_NAMES = ("koboldcpp", "ollama", "openai", "anthropic")


def _build_provider(
    provider_type: str,
    model: Optional[str],
    base_url: Optional[str],
) -> Provider:
    if provider_type == "koboldcpp":
        from app.providers.koboldcpp import KoboldCppProvider
        return KoboldCppProvider(model=model, base_url=base_url)
    if provider_type == "ollama":
        from app.providers.ollama import OllamaProvider
        return OllamaProvider(model=model, base_url=base_url)
    if provider_type == "openai":
        from app.providers.openai import OpenAIProvider
        return OpenAIProvider(model=model, base_url=base_url)
    if provider_type == "anthropic":
        from app.providers.anthropic import AnthropicProvider
        return AnthropicProvider(model=model, base_url=base_url)
    raise ValueError(f"Unknown provider: {provider_type}. Valid: {', '.join(PROVIDER_NAMES)}")


def get_provider(
    provider_type: str = "",
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Provider:
    """Build a provider.

    Raises ValueError for unknown names and ProviderError when the provider is
    misconfigured (e.g. missing API key).  SDK modules are imported lazily so a
    missing optional SDK only breaks the provider that needs it.

    A configured retry count wraps the provider in `ResilientProvider`; the
    wrapper exposes the inner provider's name, model, usage and stream.
    """
    provider_type = (provider_type or settings.llm_provider or "koboldcpp").lower()
    provider = _build_provider(provider_type, model, base_url)
    retries = max(0, settings.llm_retries)
    if not retries:
        return provider
    return ResilientProvider(
        provider, retries=retries, backoff=settings.llm_retry_backoff,
    )


__all__ = [
    "Provider", "ProviderError", "ResilientProvider", "get_provider", "PROVIDER_NAMES",
]
