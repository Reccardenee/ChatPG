from typing import Optional

import httpx

from app.config import settings
from app.providers.base import (
    Provider,
    ProviderError,
    clean_messages,
    openai_sse_delta,
    transient_for_status,
)


class KoboldCppProvider(Provider):
    """KoboldCpp through its OpenAI-compatible endpoint."""

    name = "koboldcpp"

    def __init__(self, model: Optional[str] = None, base_url: Optional[str] = None):
        self.model = model or settings.llm_model or "koboldcpp"
        self.base_url = (base_url or settings.llm_base_url or settings.koboldcpp_base_url).rstrip("/")

    async def generate(self, messages, *, max_tokens=None, temperature=None, json_mode=False,
                       response_schema=None, schema_name="response") -> str:
        payload = {
            "model": self.model,
            "messages": clean_messages(messages),
            "stream": False,
            "max_tokens": max_tokens or settings.llm_max_tokens,
            "temperature": settings.llm_temperature if temperature is None else temperature,
        }
        if response_schema:
            # KoboldCpp converts this schema to a GBNF grammar server-side.
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "schema": response_schema},
            }
        elif json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
                response = await client.post(f"{self.base_url}/v1/chat/completions", json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"KoboldCpp at {self.base_url} failed: {exc}",
                transient=transient_for_status(exc.response.status_code),
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"KoboldCpp at {self.base_url} failed: {exc}") from exc
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("KoboldCpp returned an unexpected response") from exc
        usage = data.get("usage") if isinstance(data, dict) else None
        if not isinstance(usage, dict):
            usage = {}
        self.record_usage(
            messages, text,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )
        return text

    async def stream(self, messages, *, max_tokens=None, temperature=None):
        payload = {
            "model": self.model,
            "messages": clean_messages(messages),
            "stream": True,
            "max_tokens": max_tokens or settings.llm_max_tokens,
            "temperature": settings.llm_temperature if temperature is None else temperature,
        }
        parts: list[str] = []
        try:
            async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
                async with client.stream("POST", f"{self.base_url}/v1/chat/completions", json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        delta = openai_sse_delta(line)
                        if delta:
                            parts.append(delta)
                            yield delta
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"KoboldCpp at {self.base_url} failed: {exc}",
                transient=transient_for_status(exc.response.status_code),
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"KoboldCpp at {self.base_url} failed: {exc}") from exc
        self.record_usage(messages, "".join(parts))

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/v1/models")
                return response.status_code == 200
        except httpx.HTTPError:
            return False
