from unittest.mock import patch

from fastapi.testclient import TestClient


def test_chat_requires_existing_character(client: TestClient):
    response = client.post("/chat", json={
        "character_id": "nonexistent",
        "message": "Hello",
    })
    assert response.status_code == 404


def test_chat_creates_session(client: TestClient, db_session):
    create_resp = client.post("/characters", json={"name": "Aric"})
    char_id = create_resp.json()["id"]

    with patch("app.routers.api.chat_with_character") as mock_chat:
        mock_chat.return_value = "Greetings, traveler!"

        response = client.post("/chat", json={
            "character_id": char_id,
            "message": "Hello",
        })

    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Greetings, traveler!"
    assert data["session_id"] is not None


def test_chat_reuses_session(client: TestClient, db_session):
    create_resp = client.post("/characters", json={"name": "Aric"})
    char_id = create_resp.json()["id"]
    session_id = "test-session-abc"

    with patch("app.routers.api.chat_with_character") as mock_chat:
        mock_chat.return_value = "Hello again!"
        response = client.post("/chat", json={
            "character_id": char_id,
            "message": "Hi",
            "session_id": session_id,
        })

    assert response.status_code == 200
    assert response.json()["session_id"] == session_id
