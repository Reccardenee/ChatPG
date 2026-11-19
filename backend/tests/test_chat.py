from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.services.inference import ChatResult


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
