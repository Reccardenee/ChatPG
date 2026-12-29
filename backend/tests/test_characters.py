from app.database import SessionLocal
from app.models.character import Character


def test_create_character():
    session = SessionLocal()
    char = Character(
        name="Captain Aric",
        race="Human",
        character_class="Fighter",
        alignment="Lawful Good",
        personality={"traits": ["brave", "honorable"]},
    )
    session.add(char)
    session.commit()
    session.refresh(char)

    assert char.id is not None
    assert char.name == "Captain Aric"
    assert char.personality["traits"] == ["brave", "honorable"]
    session.close()


from fastapi.testclient import TestClient


def test_create_character_api(client: TestClient):
    response = client.post("/characters", json={
        "name": "Captain Aric",
        "race": "Human",
        "character_class": "Fighter",
        "alignment": "Lawful Good",
        "personality": {"traits": ["brave"]},
    })
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Captain Aric"
    assert data["id"] is not None


def test_list_characters(client: TestClient):
    client.post("/characters", json={"name": "Aric"})
    client.post("/characters", json={"name": "Baldur"})
    response = client.get("/characters")
    assert response.status_code == 200
    assert len(response.json()) == 2


def test_get_character_not_found(client: TestClient):
    response = client.get("/characters/nonexistent")
    assert response.status_code == 404


def test_delete_character(client: TestClient):
    create = client.post("/characters", json={"name": "Aric"})
    char_id = create.json()["id"]
    response = client.delete(f"/characters/{char_id}")
    assert response.status_code == 204
    assert client.get(f"/characters/{char_id}").status_code == 404


def test_character_validation(client: TestClient):
    assert client.post("/characters", json={"name": "   "}).status_code == 422
    assert client.post("/characters", json={"name": "A", "voice_speed": 10}).status_code == 422
    assert client.post("/characters", json={"name": "A", "voice_preset": "../../etc/passwd"}).status_code == 422
    assert client.post("/characters", json={"name": "A", "voice_style": "shouty"}).status_code == 422
    assert client.post("/characters", json={"name": "A", "guardrails_config": {"strictness": 9}}).status_code == 422


def test_guardrails_are_normalized(client: TestClient):
    data = client.post("/characters", json={
        "name": "A",
        "guardrails_config": {"strictness": 4, "unknown_flag": True},
        "voice_preset": "en_US-lessac-medium",
        "voice_speed": 1.25,
        "voice_style": "whisper",
    }).json()
    assert data["guardrails_config"]["strictness"] == 4
    assert data["guardrails_config"]["enabled"] is True
    assert "unknown_flag" not in data["guardrails_config"]
    assert data["voice_speed"] == 1.25
    assert data["voice_style"] == "whisper"
    assert data["created_at"].endswith("+00:00")


def test_delete_cascades(client: TestClient, db_session):
    from app.services.memory import working_memory
    from app.services.vector_memory import vector_memory

    char_id = client.post("/characters", json={"name": "Aric"}).json()["id"]
    client.post("/scenes", json={"character_id": char_id, "name": "Tavern"})
    vector_memory.add_memory(char_id, "A memory", db=db_session)
    working_memory.add_message("s1", "user", "Hi", character_id=char_id, db=db_session)

    assert client.delete(f"/characters/{char_id}").status_code == 204
    assert client.get(f"/scenes/character/{char_id}").json() == []
    assert client.get(f"/memories/character/{char_id}").json() == []
    assert client.get("/messages/s1").json() == []
    assert client.get("/stats").json() == {
        "characters": 0, "scenes": 0, "active_scenes": 0, "memories": 0, "messages": 0,
    }


def test_delete_scene_owner_preserves_guest_memory(client: TestClient, db_session):
    from app.models.memory import Memory

    owner = client.post("/characters", json={"name": "Aric"}).json()["id"]
    guest = client.post("/characters", json={"name": "Baldur"}).json()["id"]
    scene = client.post("/scenes", json={"character_id": owner, "name": "Tavern"}).json()["id"]
    assert client.post(f"/scenes/{scene}/characters", params={"character_id": guest}).status_code == 200
    guest_scene = client.post("/scenes", json={"character_id": guest, "name": "Market"}).json()["id"]
    guest_memory = Memory(character_id=guest, scene_id=scene, summary="Met Aric at the tavern")
    other_memory = Memory(character_id=guest, scene_id=guest_scene, summary="Visited the market")
    owner_memory = Memory(character_id=owner, scene_id=scene, summary="Opened the tavern")
    db_session.add_all([guest_memory, other_memory, owner_memory])
    db_session.commit()
    guest_memory_id, other_memory_id = guest_memory.id, other_memory.id

    assert client.delete(f"/characters/{owner}").status_code == 204
    assert client.get(f"/scenes/{scene}").status_code == 404
    assert client.get(f"/memories/character/{owner}").json() == []
    memories = {memory["id"]: memory for memory in client.get(f"/memories/character/{guest}").json()}
    assert memories[guest_memory_id]["summary"] == "Met Aric at the tavern"
    assert memories[guest_memory_id]["scene_id"] is None
    assert memories[other_memory_id]["scene_id"] == guest_scene
