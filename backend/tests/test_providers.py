from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.config import settings
from app.providers import ProviderError, get_provider
from app.providers.anthropic import to_anthropic_messages
from app.providers.koboldcpp import KoboldCppProvider
from app.providers.ollama import OllamaProvider


def _response(payload: dict) -> MagicMock:
    response = MagicMock()
    response.json = lambda: payload
    response.raise_for_status = lambda: None
    return response


async def test_ollama_generate():
    provider = OllamaProvider(model="test-model")

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
        post.return_value = _response({"message": {"content": "Hello, adventurer!"}})
        result = await provider.generate(
            [{"role": "user", "content": "Hi", "timestamp": "x", "character_id": "c"}],
            json_mode=True,
        )

    assert result == "Hello, adventurer!"
    payload = post.await_args.kwargs["json"]
    assert payload["model"] == "test-model"
    assert payload["format"] == "json"
    # Extra working-memory keys never reach the API.
    assert payload["messages"] == [{"role": "user", "content": "Hi"}]


async def test_koboldcpp_uses_configured_url_and_limits(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "http://kobold.local:9999/")
    provider = KoboldCppProvider()
    assert provider.base_url == "http://kobold.local:9999"

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
        post.return_value = _response({"choices": [{"message": {"content": "Aye."}}]})
        assert await provider.generate([{"role": "user", "content": "Hi"}], max_tokens=50) == "Aye."

    assert post.await_args.args[0] == "http://kobold.local:9999/v1/chat/completions"
    assert post.await_args.kwargs["json"]["max_tokens"] == 50


async def test_connection_errors_become_provider_errors():
    provider = KoboldCppProvider(base_url="http://127.0.0.1:1")
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, side_effect=httpx.ConnectError("refused")):
        with pytest.raises(ProviderError):
            await provider.generate([{"role": "user", "content": "Hi"}])


def test_get_provider_validation(monkeypatch):
    with pytest.raises(ValueError):
        get_provider("nope")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    with pytest.raises(ProviderError):
        get_provider("anthropic")
    monkeypatch.setattr(settings, "openai_api_key", "")
    with pytest.raises(ProviderError):
        get_provider("openai")
    assert get_provider("koboldcpp").name == "koboldcpp"
    assert get_provider("ollama").name == "ollama"


def test_get_provider_default_model(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    monkeypatch.setattr(settings, "llm_model", "")
    assert get_provider("anthropic").model == settings.anthropic_default_model


def test_anthropic_message_conversion():
    system, messages = to_anthropic_messages([
        {"role": "system", "content": "You are Aric."},
        {"role": "system", "content": "Relevant memories: the king is dead."},
        {"role": "assistant", "content": "*Aric nods*"},
        {"role": "user", "content": "Hello"},
        {"role": "user", "content": "Are you there?"},
        {"role": "assistant", "content": "I am."},
        {"role": "system", "content": "Stay terse."},
    ])
    # Every system message is kept, not just the last one.
    assert system == "You are Aric.\n\nRelevant memories: the king is dead.\n\nStay terse."
    assert messages[0]["role"] == "user"
    assert messages[-1]["role"] == "user"
    roles = [m["role"] for m in messages]
    assert all(a != b for a, b in zip(roles, roles[1:])), "roles must alternate"
    assert "Hello\n\nAre you there?" in [m["content"] for m in messages]
