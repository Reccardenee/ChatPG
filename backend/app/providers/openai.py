from typing import Optional

import openai
from openai import AsyncOpenAI

from app.config import settings
from app.providers.base import Provider, ProviderError, clean_messages
from app.providers.json_schema import openai_strict_schema


class OpenAIProvider(Provider):
    name = "openai"

    def __init__(self, model: Optional[str] = None, base_url: Optional[str] = None):
        if not settings.openai_api_key:
            raise ProviderError("OPENAI_API_KEY is not set")
        self.model = model or settings.llm_model or settings.openai_default_model
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=base_url or settings.openai_base_url,
            timeout=settings.llm_timeout,
        )

    async def generate(self, messages, *, max_tokens=None, temperature=None, json_mode=False,
                       response_schema=None, schema_name="response") -> str:
        kwargs = {
            "model": self.model,
            "messages": clean_messages(messages),
            "max_tokens": max_tokens or settings.llm_max_tokens,
            "temperature": settings.llm_temperature if temperature is None else temperature,
        }
        if response_schema:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "schema": openai_strict_schema(response_schema),
                    "strict": True,
                },
            }
        elif json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            response = await self.client.chat.completions.create(**kwargs)
        except openai.OpenAIError as exc:
            raise ProviderError(f"OpenAI request failed: {exc}") from exc
        return response.choices[0].message.content or ""

    async def stream(self, messages, *, max_tokens=None, temperature=None):
        try:
            stream = await self.client.chat.completions.create(
                model=self.model,
                messages=clean_messages(messages),
                max_tokens=max_tokens or settings.llm_max_tokens,
                temperature=settings.llm_temperature if temperature is None else temperature,
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except openai.OpenAIError as exc:
            raise ProviderError(f"OpenAI request failed: {exc}") from exc

    async def health(self) -> bool:
        try:
            await self.client.models.list()
            return True
        except openai.OpenAIError:
            return False
