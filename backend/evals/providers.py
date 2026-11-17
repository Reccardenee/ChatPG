"""Provider wrappers used only by the offline eval harness."""
from __future__ import annotations

import json
from typing import AsyncIterator, Optional

from app.providers.base import Provider


class ScriptedJSONProvider(Provider):
    """Return one scripted JSON body, for deterministic write-policy evals."""

    name = "scripted"
    model = "scripted-1"

    def __init__(self, payload: dict):
        self.payload = payload
        self.calls = 0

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
        self.calls += 1
        return json.dumps(self.payload)

    async def health(self) -> bool:
        return True


class RecordingProvider(Provider):
    """Delegate to another provider and keep each raw response.

    The live write-policy eval needs the extraction JSON that the model
    actually returned, not just the rows that survived parsing.
    """

    def __init__(self, inner: Provider):
        self.inner = inner
        self.name = inner.name
        self.model = getattr(inner, "model", "")
        self.responses: list[str] = []

    @property
    def last_response(self) -> str:
        return self.responses[-1] if self.responses else ""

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
        text = await self.inner.generate(
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
            json_mode=json_mode,
            response_schema=response_schema,
            schema_name=schema_name,
        )
        self.responses.append(text)
        return text

    async def stream(
        self,
        messages: list[dict],
        *,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        async for chunk in self.inner.stream(
            messages, max_tokens=max_tokens, temperature=temperature
        ):
            yield chunk

    async def health(self) -> bool:
        return await self.inner.health()


class FixedTemperatureProvider(Provider):
    """Force a fixed temperature so eval runs are reproducible.

    The app's default temperature is deliberately creative (0.8); an eval
    baseline needs a stable setting.  The judge already uses temperature 0.0
    through `generate_json`.
    """

    def __init__(self, inner: Provider, temperature: float = 0.0):
        self.inner = inner
        self.name = inner.name
        self.model = getattr(inner, "model", "")
        self.temperature = temperature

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
        return await self.inner.generate(
            messages,
            max_tokens=max_tokens,
            temperature=self.temperature,
            json_mode=json_mode,
            response_schema=response_schema,
            schema_name=schema_name,
        )

    async def stream(
        self,
        messages: list[dict],
        *,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        async for chunk in self.inner.stream(
            messages, max_tokens=max_tokens, temperature=self.temperature
        ):
            yield chunk

    async def health(self) -> bool:
        return await self.inner.health()
