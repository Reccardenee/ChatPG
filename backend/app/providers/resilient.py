"""Bounded transport retries around a provider.

Generation is idempotent from the app's point of view: a failed call did not
persist anything, so retrying a non-stream call is safe.  A stream may already
have emitted tokens to the user, so it is retried only when the failure happens
before the first chunk.  Non-transient provider errors (bad key, 4xx) fail
immediately.
"""
import asyncio
import logging
from typing import AsyncIterator, Optional

from app.providers.base import Provider, ProviderError, ProviderUsage

logger = logging.getLogger(__name__)


class ResilientProvider(Provider):
    """Delegate to another provider and retry transient failures with backoff."""

    def __init__(self, provider: Provider, *, retries: int = 1, backoff: float = 0.5):
        self._provider = provider
        self._retries = max(0, int(retries))
        self._backoff = max(0.0, float(backoff))

    @property
    def name(self) -> str:
        return self._provider.name

    @property
    def usage(self) -> ProviderUsage:
        return self._provider.usage

    def reset_usage(self) -> None:
        self._provider.reset_usage()

    def record_usage(self, *args, **kwargs) -> ProviderUsage:
        return self._provider.record_usage(*args, **kwargs)

    def __getattr__(self, name):
        # `model`, `base_url` and provider-specific attributes remain visible.
        return getattr(self._provider, name)

    @property
    def attempts(self) -> int:
        return self._retries + 1

    async def generate(
        self,
        messages: list[dict],
        *,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        json_mode: bool = False,
        response_schema: Optional[dict] = None,
        schema_name: str = "response",
    ) -> str:
        for attempt in range(1, self.attempts + 1):
            try:
                return await self._provider.generate(
                    messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    json_mode=json_mode,
                    response_schema=response_schema,
                    schema_name=schema_name,
                )
            except ProviderError as exc:
                if not exc.transient or attempt == self.attempts:
                    raise
                logger.warning(
                    "Provider %s failed on attempt %d/%d; retrying in %.2fs: %s",
                    self.name, attempt, self.attempts, self._backoff, exc,
                )
                if self._backoff:
                    await asyncio.sleep(self._backoff)
        raise AssertionError("unreachable")  # pragma: no cover

    async def stream(
        self,
        messages: list[dict],
        *,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        for attempt in range(1, self.attempts + 1):
            yielded = False
            try:
                async for chunk in self._provider.stream(
                    messages, max_tokens=max_tokens, temperature=temperature,
                ):
                    yielded = True
                    yield chunk
                return
            except ProviderError as exc:
                if yielded or not exc.transient or attempt == self.attempts:
                    raise
                logger.warning(
                    "Provider %s failed before its first token on attempt %d/%d; "
                    "retrying in %.2fs: %s",
                    self.name, attempt, self.attempts, self._backoff, exc,
                )
                if self._backoff:
                    await asyncio.sleep(self._backoff)

    async def health(self) -> bool:
        return await self._provider.health()
