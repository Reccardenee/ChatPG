from app.providers.base import Provider
from app.providers.ollama import OllamaProvider
from app.providers.koboldcpp import KoboldCppProvider
from app.providers.anthropic import AnthropicProvider
from app.providers.openai import OpenAIProvider
from app.config import settings


def get_provider(provider_type: str = "", **kwargs) -> Provider:
    provider_type = provider_type or settings.llm_provider or "ollama"
    if provider_type == "ollama":
        return OllamaProvider(**kwargs)
    if provider_type == "koboldcpp":
        return KoboldCppProvider(**kwargs)
    if provider_type == "anthropic":
        return AnthropicProvider(**kwargs)
    if provider_type == "openai":
        return OpenAIProvider(**kwargs)
    raise ValueError(f"Unknown provider: {provider_type}")
