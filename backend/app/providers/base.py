import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import AsyncIterator, Optional


class ProviderError(Exception):
    """The LLM backend could not produce a response (unreachable, auth, 4xx/5xx).

    `transient` lets the retry wrapper distinguish a dropped connection, a
    timeout or a 429/5xx from a configuration error such as a missing API key
    or a 400.  Non-transient failures are never retried.
    """

    def __init__(self, message: str, *, transient: bool = True):
        super().__init__(message)
        self.transient = transient


def transient_for_status(status_code: Optional[int]) -> bool:
    """Return whether an HTTP status is worth retrying."""
    if status_code is None:
        return True
    return status_code in (408, 425, 429) or status_code >= 500


# Token accounting mirrors app/services/prompt_budget.py.  It lives here so
# providers do not have to import the service layer; keep the two formulas in
# sync if either changes.
MESSAGE_OVERHEAD_TOKENS = 4


def estimate_tokens(text: str) -> int:
    """Estimate tokens as roughly four characters per token."""
    return (len(text) + 3) // 4 if text else 0


def estimate_prompt_tokens(messages: list[dict]) -> int:
    """Estimated prompt cost of an OpenAI-style message list."""
    return sum(
        MESSAGE_OVERHEAD_TOKENS + estimate_tokens(str(message.get("content", "")))
        for message in messages
    )


def _token_count(value) -> Optional[int]:
    """Normalize a provider-reported token count; ignore unusable values."""
    if value is None:
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


@dataclass
class ProviderUsage:
    """Token usage accumulated by one provider instance.

    A provider may report exact counts, or only some of them.  Missing values
    are filled with the char/4 estimate and the call is counted as estimated,
    so `source` never claims more precision than the backend supplied.
    """

    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls: int = 0
    reported_calls: int = 0
    estimated_calls: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    @property
    def source(self) -> str:
        if not self.calls:
            return "none"
        if not self.estimated_calls:
            return "provider"
        if not self.reported_calls:
            return "estimated"
        return "mixed"

    def merge(self, other: "ProviderUsage") -> "ProviderUsage":
        """Add another usage snapshot in place and return self."""
        self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens
        self.calls += other.calls
        self.reported_calls += other.reported_calls
        self.estimated_calls += other.estimated_calls
        return self

    def to_dict(self) -> dict:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "calls": self.calls,
            "source": self.source,
        }


class Provider(ABC):
    name: str = "provider"

    @property
    def usage(self) -> ProviderUsage:
        """Per-instance usage, created lazily so subclasses need no super().__init__."""
        usage = getattr(self, "_usage", None)
        if usage is None:
            usage = ProviderUsage()
            self._usage = usage
        return usage

    def reset_usage(self) -> None:
        self._usage = ProviderUsage()

    def record_usage(
        self,
        messages: list[dict],
        output: str,
        *,
        prompt_tokens=None,
        completion_tokens=None,
    ) -> ProviderUsage:
        """Record one successful call, filling missing counts with estimates."""
        reported_prompt = _token_count(prompt_tokens)
        reported_completion = _token_count(completion_tokens)
        usage = self.usage
        usage.prompt_tokens += (
            reported_prompt if reported_prompt is not None else estimate_prompt_tokens(messages)
        )
        usage.completion_tokens += (
            reported_completion if reported_completion is not None else estimate_tokens(output)
        )
        usage.calls += 1
        if reported_prompt is not None and reported_completion is not None:
            usage.reported_calls += 1
        else:
            usage.estimated_calls += 1
        return usage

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
