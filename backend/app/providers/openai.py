from app.config import settings
from app.providers.base import Provider
from openai import AsyncOpenAI


class OpenAIProvider(Provider):
    def __init__(self, **kwargs):
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key or "sk-placeholder",
            base_url=settings.llm_base_url or "https://api.openai.com/v1",
        )
        self.model = kwargs.get("model") or settings.llm_model or "gpt-4o"

    async def generate(self, messages: list[dict], **kwargs) -> str:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            **kwargs,
        )
        return response.choices[0].message.content or ""
