import httpx

from app.config import settings
from app.providers.base import Provider


class OllamaProvider(Provider):
    def __init__(self, model: str | None = None, base_url: str | None = None):
        self.model = model or settings.ollama_default_model
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")

    async def generate(self, messages: list[dict]) -> str:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "messages": messages,
                    "stream": False,
                },
            )
            response.raise_for_status()
            data = response.json()
            return data["message"]["content"]
