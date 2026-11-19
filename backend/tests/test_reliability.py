"""Retry, fallback and usage accounting for the provider layer (P2 reliability)."""
import pytest

from app.config import settings
from app.providers import ProviderError, get_provider
from app.providers.base import Provider, ProviderUsage
from app.providers.resilient import ResilientProvider


class FlakyProvider(Provider):
    name = "flaky"
    model = "flaky-1"

    def __init__(self, failures: int = 1, *, transient: bool = True, partial: bool = False):
        self.failures = failures
        self.transient = transient
        self.partial = partial
        self.generate_calls = 0
        self.stream_calls = 0

    async def generate(self, messages, *, max_tokens=None, temperature=None, json_mode=False,
                       response_schema=None, schema_name="response") -> str:
        self.generate_calls += 1
        if self.generate_calls <= self.failures:
            raise ProviderError("temporary failure", transient=self.transient)
        self.record_usage(messages, "ok")
        return "ok"

    async def stream(self, messages, *, max_tokens=None, temperature=None):
        self.stream_calls += 1
        if self.stream_calls <= self.failures:
            raise ProviderError("temporary failure", transient=self.transient)
        if self.partial:
            yield "partial "
            raise ProviderError("dropped")
        yield "ok"

    async def health(self) -> bool:
        return True


async def test_resilient_generate_retries_transient_errors():
    inner = FlakyProvider(failures=1)
    provider = ResilientProvider(inner, retries=2, backoff=0)

    assert await provider.generate([{"role": "user", "content": "Hi"}]) == "ok"
    assert inner.generate_calls == 2
    assert provider.usage.calls == 1


async def test_resilient_generate_gives_up_after_the_retry_budget():
    inner = FlakyProvider(failures=99)
    provider = ResilientProvider(inner, retries=2, backoff=0)

    with pytest.raises(ProviderError):
        await provider.generate([{"role": "user", "content": "Hi"}])
    assert inner.generate_calls == 3


async def test_resilient_generate_does_not_retry_non_transient_errors():
    inner = FlakyProvider(failures=99, transient=False)
    provider = ResilientProvider(inner, retries=3, backoff=0)

    with pytest.raises(ProviderError):
        await provider.generate([{"role": "user", "content": "Hi"}])
    assert inner.generate_calls == 1


async def test_resilient_stream_retries_before_the_first_token():
    inner = FlakyProvider(failures=1)
    provider = ResilientProvider(inner, retries=1, backoff=0)

    chunks = [chunk async for chunk in provider.stream([{"role": "user", "content": "Hi"}])]
    assert chunks == ["ok"]
    assert inner.stream_calls == 2


async def test_resilient_stream_never_retries_after_a_token():
    inner = FlakyProvider(failures=0, partial=True)
    provider = ResilientProvider(inner, retries=3, backoff=0)

    chunks = []
    with pytest.raises(ProviderError):
        async for chunk in provider.stream([{"role": "user", "content": "Hi"}]):
            chunks.append(chunk)
    assert chunks == ["partial "]
    assert inner.stream_calls == 1


def test_provider_usage_merge_and_source():
    reported = ProviderUsage(prompt_tokens=10, completion_tokens=4, calls=1, reported_calls=1)
    estimated = ProviderUsage(prompt_tokens=5, completion_tokens=2, calls=1, estimated_calls=1)

    total = ProviderUsage().merge(reported).merge(estimated)

    assert total.prompt_tokens == 15
    assert total.completion_tokens == 6
    assert total.calls == 2
    assert total.source == "mixed"
    assert total.to_dict()["total_tokens"] == 21


def test_get_provider_wraps_with_resilient_provider(monkeypatch):
    monkeypatch.setattr(settings, "llm_retries", 2)
    provider = get_provider("ollama", model="test-model")

    assert isinstance(provider, ResilientProvider)
    assert provider.name == "ollama"
    assert provider.model == "test-model"
    assert provider.attempts == 3


def test_get_provider_can_disable_retries(monkeypatch):
    monkeypatch.setattr(settings, "llm_retries", 0)

    provider = get_provider("ollama", model="test-model")

    assert not isinstance(provider, ResilientProvider)
    assert provider.name == "ollama"


def test_fallback_defaults_to_disabled(monkeypatch):
    monkeypatch.setattr(settings, "llm_fallback_providers", "")
    assert settings.fallback_providers() == []
    monkeypatch.setattr(settings, "llm_fallback_providers", " Ollama , OPENAI ")
    assert settings.fallback_providers() == ["ollama", "openai"]
