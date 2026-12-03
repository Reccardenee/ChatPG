from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.config import settings
from app.providers.base import ProviderError
from app.routers.api import _fallback_providers
from app.schemas.chat import ChatRequest
from app.services.inference import ChatResult
from tests.conftest import FakeProvider


def test_chat_requires_existing_character(client: TestClient):
    response = client.post("/chat", json={
        "character_id": "nonexistent",
        "message": "Hello",
    })
    assert response.status_code == 404


def test_chat_rejects_empty_message(client: TestClient):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]
    response = client.post("/chat", json={"character_id": char_id, "message": ""})
    assert response.status_code == 422


def test_chat_unknown_provider_is_400(client: TestClient):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]
    response = client.post("/chat", json={"character_id": char_id, "message": "Hi", "provider": "nope"})
    assert response.status_code == 400
    assert "Unknown provider" in response.json()["detail"]


def test_chat_unknown_scene_is_404(client: TestClient):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]
    response = client.post("/chat", json={"character_id": char_id, "message": "Hi", "scene_id": "missing"})
    assert response.status_code == 404


def test_chat_rejects_an_ended_scene(client: TestClient, fake_provider):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]
    scene = client.post("/scenes", json={"character_id": char_id, "name": "Finished"}).json()
    client.post(f"/scenes/{scene['id']}/end")

    body = {"character_id": char_id, "message": "One more line?", "scene_id": scene["id"]}
    with patch("app.routers.api.get_provider", return_value=fake_provider):
        response = client.post("/chat", json=body)
        stream = client.post("/chat/stream", json=body)

    assert response.status_code == 409
    assert "ended" in response.json()["detail"].lower()
    assert stream.status_code == 409


def test_chat_exposes_why_the_speaker_answered(client: TestClient, fake_provider):
    aria = client.post("/characters", json={"name": "Aria"}).json()["id"]
    bran = client.post("/characters", json={"name": "Bran"}).json()["id"]
    scene = client.post("/scenes", json={"character_id": aria, "name": "Crossroads"}).json()
    client.post(
        f"/scenes/{scene['id']}/characters", params={"character_id": bran}
    )

    with patch("app.routers.api.get_provider", return_value=fake_provider), \
         patch("app.routers.api.run_memory_extraction", new_callable=AsyncMock):
        response = client.post("/chat", json={
            "character_id": aria,
            "message": "Bran, what do you make of this?",
            "scene_id": scene["id"],
            "target_npc": bran,
        })

    assert response.status_code == 200
    data = response.json()
    assert data["character_id"] == bran
    assert data["speaker_reason"] == "explicit target"


def test_chat_forwards_model_selection(client: TestClient):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]

    with patch("app.routers.api.get_provider") as get_provider, \
         patch("app.routers.api.respond", new_callable=AsyncMock) as mock_respond:
        mock_respond.return_value = ChatResult(message="Hello.")
        response = client.post("/chat", json={
            "character_id": char_id,
            "message": "Hi",
            "provider": "ollama",
            "model": "llama3.2",
        })

    assert response.status_code == 200
    get_provider.assert_called_once_with("ollama", model="llama3.2")


def test_chat_creates_session(client: TestClient):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]

    with patch("app.routers.api.respond", new_callable=AsyncMock) as mock_respond:
        mock_respond.return_value = ChatResult(
            message="Greetings, traveler!", emotion="happy", character_id=char_id, character_name="Aric",
        )
        response = client.post("/chat", json={"character_id": char_id, "message": "Hello"})

    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Greetings, traveler!"
    assert data["emotion"] == "happy"
    assert data["character_name"] == "Aric"
    assert data["session_id"]


def test_chat_reuses_session(client: TestClient):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]
    session_id = "test-session-abc"

    with patch("app.routers.api.respond", new_callable=AsyncMock) as mock_respond:
        mock_respond.return_value = ChatResult(message="Hello again!")
        response = client.post("/chat", json={
            "character_id": char_id,
            "message": "Hi",
            "session_id": session_id,
        })

    assert response.status_code == 200
    assert response.json()["session_id"] == session_id
    assert mock_respond.await_args.args[1] == session_id


def test_chat_end_to_end_with_fake_provider(client: TestClient, fake_provider):
    """The real pipeline (classify -> generate -> validate -> persist) runs."""
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]

    with patch("app.routers.api.get_provider", return_value=fake_provider), \
         patch("app.routers.api.run_memory_extraction", new_callable=AsyncMock) as extraction:
        response = client.post("/chat", json={"character_id": char_id, "message": "Hello there"})

    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Well met, traveler."
    assert data["intent"] == "in_character"
    assert data["emotion"] == "happy"
    assert fake_provider.kinds() == ["classify", "reply", "validate"]
    # Memory extraction is scheduled as a background task with the latest exchange.
    assert extraction.call_count == 1
    exchange = extraction.call_args.args[1]
    assert [m["role"] for m in exchange] == ["user", "assistant"]

    messages = client.get(f"/messages/{data['session_id']}").json()
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "Hello there"),
        ("assistant", "Well met, traveler."),
    ]


def test_chat_provider_failure_is_503(client: TestClient, fake_provider):
    from app.providers.base import ProviderError

    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]

    async def boom(*_args, **_kwargs):
        raise ProviderError("connection refused")

    fake_provider.generate = boom
    with patch("app.routers.api.get_provider", return_value=fake_provider):
        response = client.post("/chat", json={"character_id": char_id, "message": "Hello"})
    assert response.status_code == 503
    assert "fake" in response.json()["detail"]


def test_chat_reports_provider_and_usage(client: TestClient, fake_provider):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]

    with patch("app.routers.api.get_provider", return_value=fake_provider), \
         patch("app.routers.api.run_memory_extraction", new_callable=AsyncMock):
        response = client.post("/chat", json={"character_id": char_id, "message": "Hello"})

    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "fake"
    assert data["model"] is None
    assert data["fallback_used"] is False
    # classify + reply + validate
    assert data["usage"]["calls"] == 3
    assert data["usage"]["source"] == "estimated"
    assert data["usage"]["prompt_tokens"] > 0
    assert data["usage"]["completion_tokens"] > 0
    assert data["usage"]["total_tokens"] == (
        data["usage"]["prompt_tokens"] + data["usage"]["completion_tokens"]
    )


def test_fallback_chain_skips_primary_and_missing_providers(monkeypatch):
    primary = FakeProvider()
    primary.name = "koboldcpp"
    fallback = FakeProvider()
    fallback.name = "ollama"
    monkeypatch.setattr(settings, "llm_fallback_providers", "koboldcpp, ollama, openai")

    with patch(
        "app.routers.api.get_provider",
        side_effect=[fallback, ProviderError("OPENAI_API_KEY is not set", transient=False)],
    ) as get_provider:
        result = _fallback_providers(ChatRequest(character_id="c", message="hi"), primary)

    assert result == [fallback]
    assert [call.args[0] for call in get_provider.call_args_list] == ["ollama", "openai"]


def test_fallback_chain_is_disabled_by_an_explicit_model(monkeypatch):
    primary = FakeProvider()
    monkeypatch.setattr(settings, "llm_fallback_providers", "ollama")

    with patch("app.routers.api.get_provider") as get_provider:
        result = _fallback_providers(
            ChatRequest(character_id="c", message="hi", model="llama3.2"), primary,
        )

    assert result == []
    get_provider.assert_not_called()


def test_chat_uses_configured_fallback_and_keeps_one_user_message(
    client: TestClient, monkeypatch,
):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]
    primary = FakeProvider()
    primary.name = "primary"
    fallback = FakeProvider(reply="Fallback reply.")
    fallback.name = "fallback"

    async def down(*_args, **_kwargs):
        raise ProviderError("connection refused")

    primary.generate = down
    monkeypatch.setattr(settings, "llm_fallback_providers", "ollama")
    session_id = "fallback-session"

    with patch("app.routers.api.get_provider", side_effect=[primary, fallback]), \
         patch("app.routers.api.run_memory_extraction", new_callable=AsyncMock):
        response = client.post("/chat", json={
            "character_id": char_id, "message": "Hello", "session_id": session_id,
        })

    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Fallback reply."
    assert data["provider"] == "fallback"
    assert data["fallback_used"] is True
    assert data["usage"]["calls"] == 2  # fallback reply + validation
    assert data["usage"]["source"] == "estimated"
    assert fallback.kinds() == ["reply", "validate"]

    messages = client.get(f"/messages/{session_id}").json()
    assert [m["role"] for m in messages] == ["user", "assistant"]


def test_explicit_provider_never_uses_fallback(client: TestClient, monkeypatch):
    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]
    primary = FakeProvider()
    primary.name = "primary"

    async def down(*_args, **_kwargs):
        raise ProviderError("connection refused")

    primary.generate = down
    monkeypatch.setattr(settings, "llm_fallback_providers", "ollama")

    with patch("app.routers.api.get_provider", side_effect=[primary]) as get_provider:
        response = client.post("/chat", json={
            "character_id": char_id, "message": "Hello", "provider": "ollama",
        })

    assert response.status_code == 503
    assert get_provider.call_count == 1
    assert "primary" in response.json()["detail"]
