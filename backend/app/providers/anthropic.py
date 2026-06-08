from anthropic import AsyncAnthropic

from app.providers.base import Provider
from app.config import settings


class AnthropicProvider(Provider):
    def __init__(self, model: str | None = None):
        self.client = AsyncAnthropic(
            api_key=settings.anthropic_api_key or "sk-placeholder",
        )
        self.model = model or settings.llm_model or "claude-3-5-haiku-latest"

    async def generate(self, messages: list[dict]) -> str:
        system_msg = None
        converted = []
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                converted.append({"role": msg["role"], "content": msg["content"]})

        response = await self.client.messages.create(
            model=self.model,
            system=system_msg,
            messages=converted,
            max_tokens=1024,
        )
        return response.content[0].text if response.content else ""
