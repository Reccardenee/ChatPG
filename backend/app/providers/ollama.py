import json
from typing import Optional

import httpx

from app.config import settings
from app.providers.base import (
    Provider,
    ProviderError,
    clean_messages,
    transient_for_status,
)


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, model: Optional[str] = None, base_url: Optional[str] = None):
        self.model = model or settings.llm_model or settings.ollama_default_model
        self.base_url = (base_url or settings.llm_base_url or settings.ollama_base_url).rstrip("/")

    async def generate(self, messages, *, max_tokens=None, temperature=None, json_mode=False,
                       response_schema=None, schema_name="response") -> str:
        payload = {
            "model": self.model,
            "messages": clean_messages(messages),
            "stream": False,
            "options": {
                "num_predict": max_tokens or settings.llm_max_tokens,
                "temperature": settings.llm_temperature if temperature is None else temperature,
            },
        }
        if response_schema:
            # Ollama structured outputs: `format` accepts a JSON Schema object.
            payload["format"] = response_schema
        elif json_mode:
            payload["format"] = "json"
        try:
            async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
                response = await client.post(f"{self.base_url}/api/chat", json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"Ollama at {self.base_url} failed: {exc}",
                transient=transient_for_status(exc.response.status_code),
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama at {self.base_url} failed: {exc}") from exc
        try:
            text = data["message"]["content"] or ""
        except (KeyError, TypeError) as exc:
            raise ProviderError("Ollama returned an unexpected response") from exc
        self.record_usage(
            messages, text,
            prompt_tokens=data.get("prompt_eval_count"),
            completion_tokens=data.get("eval_count"),
        )
        return text

    async def stream(self, messages, *, max_tokens=None, temperature=None):
        payload = {
            "model": self.model,
            "messages": clean_messages(messages),
            "stream": True,
            "options": {
                "num_predict": max_tokens or settings.llm_max_tokens,
                "temperature": settings.llm_temperature if temperature is None else temperature,
            },
        }
        parts: list[str] = []
        recorded = False
        try:
            async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
                async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as response:
                    response.raise_for_status()
                    # Newline-delimited JSON: {"message": {"content": "..."}, "done": false}
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        content = (chunk.get("message") or {}).get("content")
                        if content:
                            parts.append(content)
                            yield content
                        if chunk.get("done"):
                            self.record_usage(
                                messages, "".join(parts),
                                prompt_tokens=chunk.get("prompt_eval_count"),
                                completion_tokens=chunk.get("eval_count"),
                            )
                            recorded = True
                            break
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"Ollama at {self.base_url} failed: {exc}",
                transient=transient_for_status(exc.response.status_code),
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama at {self.base_url} failed: {exc}") from exc
        if not recorded:
            self.record_usage(messages, "".join(parts))

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                return response.status_code == 200
        except httpx.HTTPError:
            return False
