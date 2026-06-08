from unittest.mock import AsyncMock, patch

import pytest

from app.providers.ollama import OllamaProvider


@pytest.mark.asyncio
async def test_ollama_generate():
    provider = OllamaProvider(model="test-model")

    mock_response = AsyncMock()
    mock_response.json = lambda: {
        "message": {"content": "Hello, adventurer!"}
    }
    mock_response.raise_for_status = lambda: None

    with patch("httpx.AsyncClient.post", return_value=mock_response):
        result = await provider.generate([{"role": "user", "content": "Hi"}])

    assert result == "Hello, adventurer!"
