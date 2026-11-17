import json
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional


class ProviderError(Exception):
    """The LLM backend could not produce a response (unreachable, auth, 4xx/5xx)."""


class Provider(ABC):
    name: str = "provider"

    @abstractmethod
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
        """Return the assistant reply for an OpenAI-style message list.

        `json_mode` asks the backend to constrain output to a JSON object when
        it supports it; callers must still parse defensively.

        `response_schema` is the stronger contract: a JSON Schema emitted from
        the caller's Pydantic model.  Providers that support structured output
        enforce it natively (OpenAI `json_schema`, Ollama `format`, KoboldCpp
        `json_schema` converted to GBNF, Anthropic tool use); providers that do
        not fall back to `json_mode` and rely on the caller's retry.
        """

    async def stream(
        self,
        messages: list[dict],
        *,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        """Yield the reply in chunks as it is generated.

        The default yields the whole reply at once, so providers without native
        streaming still work with streaming clients.
        """
        yield await self.generate(messages, max_tokens=max_tokens, temperature=temperature)

    @abstractmethod
    async def health(self) -> bool:
        """Return True when the backend is reachable and configured."""


def openai_sse_delta(line: str) -> Optional[str]:
    """Text delta of one OpenAI-compatible SSE line ("data: {...}"), if any."""
    if not line.startswith("data:"):
        return None
    data = line[5:].strip()
    if not data or data == "[DONE]":
        return None
    try:
        chunk = json.loads(data)
    except json.JSONDecodeError:
        return None
    choices = chunk.get("choices") or [{}]
    return (choices[0].get("delta") or {}).get("content") or None


def clean_messages(messages: list[dict]) -> list[dict]:
    """Keep only the keys every chat API accepts (working memory adds extras)."""
    return [{"role": m["role"], "content": m["content"]} for m in messages]
