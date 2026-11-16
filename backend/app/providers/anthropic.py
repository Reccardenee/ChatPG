from typing import Optional

import anthropic
from anthropic import AsyncAnthropic

from app.config import settings
from app.providers.base import Provider, ProviderError


def to_anthropic_messages(messages: list[dict]) -> tuple[str, list[dict]]:
    """Split OpenAI-style messages into (system, messages) for the Messages API.

    - every system message is concatenated into the top-level system prompt
      (persona, memories and scene would otherwise overwrite each other);
    - consecutive turns with the same role are merged;
    - the conversation must start and end with a user turn (no prefill).
    """
    system_parts: list[str] = []
    converted: list[dict] = []
    for msg in messages:
        content = (msg.get("content") or "").strip()
        if msg["role"] == "system":
            if content:
                system_parts.append(content)
            continue
        if not content:
            continue
        if converted and converted[-1]["role"] == msg["role"]:
            converted[-1]["content"] += "\n\n" + content
        else:
            converted.append({"role": msg["role"], "content": content})

    if not converted or converted[0]["role"] != "user":
        converted.insert(0, {"role": "user", "content": "(The scene begins.)"})
    if converted[-1]["role"] != "user":
        converted.append({"role": "user", "content": "(Continue.)"})
    return "\n\n".join(system_parts), converted


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, model: Optional[str] = None, base_url: Optional[str] = None):
        if not settings.anthropic_api_key:
            raise ProviderError("ANTHROPIC_API_KEY is not set")
        self.model = model or settings.llm_model or settings.anthropic_default_model
        self.client = AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            base_url=base_url or None,
            timeout=settings.llm_timeout,
        )

    async def generate(self, messages, *, max_tokens=None, temperature=None, json_mode=False) -> str:
        # `temperature` is intentionally not forwarded: current Claude models
        # reject non-default sampling parameters.  JSON output is requested
        # through the prompt, which every JSON caller already does.
        system, converted = to_anthropic_messages(messages)
        kwargs = {
            "model": self.model,
            "max_tokens": max_tokens or settings.llm_max_tokens,
            "messages": converted,
        }
        if system:
            kwargs["system"] = system
        try:
            response = await self.client.messages.create(**kwargs)
        except anthropic.APIError as exc:
            raise ProviderError(f"Anthropic request failed: {exc}") from exc
        if response.stop_reason == "refusal":
            raise ProviderError("The model declined to answer this request")
        return "".join(block.text for block in response.content if block.type == "text")

    async def stream(self, messages, *, max_tokens=None, temperature=None):
        system, converted = to_anthropic_messages(messages)
        kwargs = {
            "model": self.model,
            "max_tokens": max_tokens or settings.llm_max_tokens,
            "messages": converted,
        }
        if system:
            kwargs["system"] = system
        try:
            async with self.client.messages.stream(**kwargs) as stream:
                async for text in stream.text_stream:
                    yield text
                final = await stream.get_final_message()
        except anthropic.APIError as exc:
            raise ProviderError(f"Anthropic request failed: {exc}") from exc
        if final.stop_reason == "refusal":
            raise ProviderError("The model declined to answer this request")

    async def health(self) -> bool:
        try:
            await self.client.models.list(limit=1)
            return True
        except anthropic.APIError:
            return False
