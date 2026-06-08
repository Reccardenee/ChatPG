from unittest.mock import patch
from fastapi.testclient import TestClient


def test_full_flow(client: TestClient):
    # 1. Create a character
    create = client.post("/characters", json={
        "name": "Captain Aric",
        "race": "Human",
        "character_class": "Fighter",
        "alignment": "Lawful Good",
        "personality": {"traits": ["brave", "honorable"]},
    })
    assert create.status_code == 201
    char_id = create.json()["id"]

    # 2. Import a character via JSON
    import_resp = client.post(
        "/characters/import",
        files={"file": ("baldur.json", b'{"name": "Baldur", "race": "Dwarf", "class": "Cleric"}', "application/json")},
    )
    assert import_resp.status_code == 201

    # 3. List characters
    chars = client.get("/characters")
    assert len(chars.json()) == 2

    # 4. Create a scene
    scene = client.post("/scenes", json={
        "character_id": char_id,
        "name": "The Quest Begins",
    })
    assert scene.status_code == 201
    scene_id = scene.json()["id"]

    # 5. Chat with Aric (mocked inference)
    with patch("app.routers.api.chat_with_character") as mock_chat:
        mock_chat.return_value = "I am ready for battle!"
        chat_resp = client.post("/chat", json={
            "character_id": char_id,
            "message": "Prepare for the quest!",
            "scene_id": scene_id,
        })
    assert chat_resp.status_code == 200
    data = chat_resp.json()
    assert data["message"] == "I am ready for battle!"
    session_id = data["session_id"]

    # 6. Continue the same session
    with patch("app.routers.api.chat_with_character") as mock_chat:
        mock_chat.return_value = "What's our first move?"
        chat_resp2 = client.post("/chat", json={
            "character_id": char_id,
            "message": "We head north.",
            "session_id": session_id,
        })
    assert chat_resp2.status_code == 200
    assert chat_resp2.json()["session_id"] == session_id

    # 7. Get messages
    msgs = client.get(f"/messages/{session_id}")
    assert msgs.status_code == 200

    # 8. End scene
    ended = client.post(f"/scenes/{scene_id}/end")
    assert ended.status_code == 200
    assert ended.json()["status"] == "ended"

    # 9. Update character
    update = client.put(f"/characters/{char_id}", json={"alignment": "Chaotic Good"})
    assert update.status_code == 200
    assert update.json()["alignment"] == "Chaotic Good"

    # 10. Delete character
    delete = client.delete(f"/characters/{char_id}")
    assert delete.status_code == 204
    assert client.get(f"/characters/{char_id}").status_code == 404


def test_health_endpoint(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
