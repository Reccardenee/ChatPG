from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.inference import ChatResult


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

    # 5. Chat with Aric (orchestration mocked)
    with patch("app.routers.api.respond", new_callable=AsyncMock) as mock_chat:
        mock_chat.return_value = ChatResult(message="I am ready for battle!")
        chat_resp = client.post("/chat", json={
            "character_id": char_id,
            "message": "Prepare for the quest!",
            "scene_id": scene_id,
        })
    assert chat_resp.status_code == 200
    data = chat_resp.json()
    assert data["message"] == "I am ready for battle!"
    assert data["scene_id"] == scene_id
    session_id = data["session_id"]

    # 6. Continue the same session
    with patch("app.routers.api.respond", new_callable=AsyncMock) as mock_chat:
        mock_chat.return_value = ChatResult(message="What's our first move?")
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

    # 10. Delete character (cascades to its scenes)
    delete = client.delete(f"/characters/{char_id}")
    assert delete.status_code == 204
    assert client.get(f"/characters/{char_id}").status_code == 404
    assert client.get(f"/scenes/{scene_id}").status_code == 404


def test_health_endpoint(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_memory_endpoints(client: TestClient, db_session: Session):
    from app.services.vector_memory import vector_memory

    # 1. Create a character
    create = client.post("/characters", json={"name": "Meren", "race": "Elf"})
    assert create.status_code == 201
    char_id = create.json()["id"]

    # 2. Seed two memories via the service directly
    mem1 = vector_memory.add_memory(
        character_id=char_id, summary="Met a stranger in the woods",
        content="A hooded figure offered a quest", memory_type="episodic",
        importance=0.8, db=db_session,
    )
    mem2 = vector_memory.add_memory(
        character_id=char_id, summary="Elves are long-lived",
        content="Elven lifespan spans millennia", memory_type="semantic",
        importance=0.6, db=db_session,
    )

    # 3. GET /memories/character/{id} — list all
    resp = client.get(f"/memories/character/{char_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    ids = [m["id"] for m in data]
    assert mem1.id in ids
    assert mem2.id in ids
    assert data[0]["timestamp"].endswith("+00:00")

    # 4. GET with memory_type filter and text search
    resp = client.get(f"/memories/character/{char_id}?memory_type=semantic")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["memory_type"] == "semantic"
    resp = client.get(f"/memories/character/{char_id}?q=hooded")
    assert [m["id"] for m in resp.json()] == [mem1.id]

    # 5. GET /memories/{id} — single
    resp = client.get(f"/memories/{mem1.id}")
    assert resp.status_code == 200
    assert resp.json()["summary"] == "Met a stranger in the woods"
    assert resp.json()["importance"] == 0.8

    # 6. GET /memories/{nonexistent} — 404
    resp = client.get("/memories/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404

    # 7. PUT /memories/{id} — update
    resp = client.put(f"/memories/{mem1.id}", json={
        "summary": "Met a mysterious stranger",
        "importance": 0.95,
    })
    assert resp.status_code == 200
    assert resp.json()["summary"] == "Met a mysterious stranger"
    assert resp.json()["importance"] == 0.95

    # 7b. PUT with invalid values — 422
    assert client.put(f"/memories/{mem1.id}", json={"importance": "high"}).status_code == 422
    assert client.put(f"/memories/{mem1.id}", json={"importance": 3}).status_code == 422
    assert client.put(f"/memories/{mem1.id}", json={"memory_type": "dream"}).status_code == 422

    # 8. PUT /memories/{nonexistent} — 404
    resp = client.put("/memories/00000000-0000-0000-0000-000000000000",
                      json={"summary": "nope"})
    assert resp.status_code == 404

    # 9. DELETE /memories/{id}
    resp = client.delete(f"/memories/{mem2.id}")
    assert resp.status_code == 204

    # 10. Verify deletion
    resp = client.get(f"/memories/{mem2.id}")
    assert resp.status_code == 404
    resp = client.get(f"/memories/character/{char_id}")
    assert len(resp.json()) == 1

    # 11. DELETE /memories/{nonexistent} — 404
    resp = client.delete("/memories/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404

    # 12. POST /memories/character/{id} — manual memory
    resp = client.post(f"/memories/character/{char_id}", json={
        "summary": "The king is dead", "memory_type": "semantic", "importance": 0.9,
    })
    assert resp.status_code == 201
    assert resp.json()["summary"] == "The king is dead"
    assert resp.json()["source"] == "manual"
    assert resp.json()["trust"] == "untrusted"
    assert resp.json()["secret"] is False
    assert client.post("/memories/character/missing", json={"summary": "x"}).status_code == 404

    # 13. Secret memories round-trip and can be made public again.
    resp = client.post(f"/memories/character/{char_id}", json={
        "summary": "The queen hid the heir", "secret": True,
    })
    assert resp.status_code == 201
    secret_id = resp.json()["id"]
    assert resp.json()["secret"] is True
    resp = client.put(f"/memories/{secret_id}", json={"secret": False})
    assert resp.status_code == 200
    assert resp.json()["secret"] is False


def test_stats_and_providers(client: TestClient):
    assert client.get("/stats").json()["characters"] == 0
    providers = client.get("/providers").json()
    assert {p["name"] for p in providers} == {"koboldcpp", "ollama", "openai", "anthropic"}
    assert sum(p["default"] for p in providers) == 1


def test_llm_health_reports_unknown_provider(client: TestClient):
    data = client.get("/health/llm?provider=nope").json()
    assert data["status"] == "error"
