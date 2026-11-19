import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.config import settings
from app.providers import ProviderError, get_provider
from app.providers.anthropic import AnthropicProvider, to_anthropic_messages
from app.providers.koboldcpp import KoboldCppProvider
from app.providers.ollama import OllamaProvider
from app.providers.openai import OpenAIProvider


def _response(payload: dict) -> MagicMock:
    response = MagicMock()
    response.json = lambda: payload
    response.raise_for_status = lambda: None
    return response


async def test_ollama_reports_provider_usage():
    provider = OllamaProvider(model="test-model")

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
        post.return_value = _response({
            "message": {"content": "Hello"},
            "prompt_eval_count": 11,
            "eval_count": 4,
        })
        await provider.generate([{"role": "user", "content": "Hi"}])

    assert provider.usage.prompt_tokens == 11
    assert provider.usage.completion_tokens == 4
    assert provider.usage.total_tokens == 15
    assert provider.usage.calls == 1
    assert provider.usage.source == "provider"


async def test_usage_falls_back_to_char_estimate():
    provider = OllamaProvider(model="test-model")

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
        post.return_value = _response({"message": {"content": "Hello"}})
        await provider.generate([{"role": "user", "content": "Hi"}])

    # 4 message-overhead tokens + ceil(2/4) prompt, ceil(5/4) completion.
    assert provider.usage.prompt_tokens == 5
    assert provider.usage.completion_tokens == 2
    assert provider.usage.source == "estimated"


async def test_koboldcpp_reports_openai_usage():
    provider = KoboldCppProvider(model="test-model")

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
        post.return_value = _response({
            "choices": [{"message": {"content": "Aye."}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 3},
        })
        await provider.generate([{"role": "user", "content": "Hi"}])

    assert provider.usage.prompt_tokens == 7
    assert provider.usage.completion_tokens == 3
    assert provider.usage.source == "provider"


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


async def test_koboldcpp_generate_uses_json_schema_response_format():
    provider = KoboldCppProvider(model="test-model")
    schema = {"type": "object", "properties": {"intent": {"type": "string"}}}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
        post.return_value = _response({"choices": [{"message": {"content": "{}"}}]})
        await provider.generate(
            [{"role": "user", "content": "Hi"}],
            response_schema=schema,
            schema_name="IntentResult",
        )

    payload = post.await_args.kwargs["json"]
    assert payload["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "IntentResult", "schema": schema},
    }


async def test_ollama_generate_uses_json_schema_as_format():
    provider = OllamaProvider(model="test-model")
    schema = {"type": "object", "properties": {"passed": {"type": "boolean"}}}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
        post.return_value = _response({"message": {"content": "{}"}})
        await provider.generate(
            [{"role": "user", "content": "Hi"}], response_schema=schema,
        )

    payload = post.await_args.kwargs["json"]
    assert payload["format"] == schema


async def test_openai_generate_uses_strict_json_schema(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    provider = OpenAIProvider(model="test-model")
    completion = MagicMock()
    completion.choices = [MagicMock()]
    completion.choices[0].message.content = '{"intent": "in_character"}'
    provider.client = MagicMock()
    provider.client.chat.completions.create = AsyncMock(return_value=completion)
    schema = {
        "type": "object",
        "properties": {"intent": {"type": "string", "default": "in_character"}},
    }

    result = await provider.generate(
        [{"role": "user", "content": "Hi"}],
        response_schema=schema,
        schema_name="IntentResult",
    )

    assert result == '{"intent": "in_character"}'
    kwargs = provider.client.chat.completions.create.await_args.kwargs
    response_format = kwargs["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["name"] == "IntentResult"
    assert response_format["json_schema"]["strict"] is True
    assert response_format["json_schema"]["schema"]["additionalProperties"] is False
    assert response_format["json_schema"]["schema"]["required"] == ["intent"]
    assert "default" not in json.dumps(response_format)


async def test_openai_reports_usage(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    provider = OpenAIProvider(model="test-model")
    completion = MagicMock()
    completion.choices = [MagicMock()]
    completion.choices[0].message.content = "Hello"
    completion.usage = MagicMock(prompt_tokens=9, completion_tokens=2)
    provider.client = MagicMock()
    provider.client.chat.completions.create = AsyncMock(return_value=completion)

    await provider.generate([{"role": "user", "content": "Hi"}])

    assert provider.usage.prompt_tokens == 9
    assert provider.usage.completion_tokens == 2
    assert provider.usage.source == "provider"


async def test_anthropic_generate_uses_a_forced_tool(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    provider = AnthropicProvider(model="test-model")
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.input = {"outcome": "accepted"}
    response = MagicMock()
    response.stop_reason = "end_turn"
    response.content = [tool_block]
    provider.client = MagicMock()
    provider.client.messages.create = AsyncMock(return_value=response)
    schema = {"type": "object", "properties": {"outcome": {"type": "string"}}}

    result = await provider.generate(
        [{"role": "user", "content": "Hi"}],
        response_schema=schema,
        schema_name="ConvincingResult",
    )

    assert json.loads(result) == {"outcome": "accepted"}
    kwargs = provider.client.messages.create.await_args.kwargs
    assert kwargs["tool_choice"] == {"type": "tool", "name": "ConvincingResult"}
    assert kwargs["tools"] == [{
        "name": "ConvincingResult",
        "description": "Return the structured result for this task.",
        "input_schema": schema,
    }]


async def test_anthropic_reports_usage(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    provider = AnthropicProvider(model="test-model")
    block = MagicMock()
    block.type = "text"
    block.text = "Hello"
    response = MagicMock()
    response.stop_reason = "end_turn"
    response.content = [block]
    response.usage = MagicMock(input_tokens=8, output_tokens=5)
    provider.client = MagicMock()
    provider.client.messages.create = AsyncMock(return_value=response)

    result = await provider.generate([{"role": "user", "content": "Hi"}])

    assert result == "Hello"
    assert provider.usage.prompt_tokens == 8
    assert provider.usage.completion_tokens == 5
    assert provider.usage.source == "provider"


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
