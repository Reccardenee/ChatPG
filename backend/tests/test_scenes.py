from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.models.memory import Memory
from app.models.message import Message
from app.services.inference import ChatResult


def test_create_scene(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    response = client.post("/scenes", json={
        "character_id": char["id"],
        "name": "The Dark Forest",
        "description": "A spooky forest at night.",
    })
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "The Dark Forest"
    assert data["status"] == "active"
    assert data["character_ids"] == [char["id"]]
    assert data["id"] is not None


def test_create_scene_requires_existing_character(client: TestClient):
    assert client.post("/scenes", json={"character_id": "missing", "name": "X"}).status_code == 404
    assert client.post("/scenes", json={"character_id": "", "name": "X"}).status_code == 422


def test_active_scene_includes_its_own_last_conversation(client: TestClient, db_session):
    assert client.get("/scenes/active").json() is None
    character = client.post("/characters", json={"name": "Aric"}).json()
    scene = client.post("/scenes", json={"character_id": character["id"], "name": "The Watch"}).json()
    assert client.get("/scenes/active").json()["session_id"] is None

    db_session.add(Message(
        session_id="scene-session", scene_id=scene["id"], character_id=character["id"],
        role="narrator", content="The watch bell rings.",
    ))
    db_session.commit()
    db_session.add_all([
        Message(session_id=f"solo-{index}", character_id=character["id"], role="user", content="Hello")
        for index in range(8)
    ])
    db_session.commit()

    assert "scene-session" not in {session["session_id"] for session in client.get("/sessions/recent?limit=6").json()}
    active = client.get("/scenes/active").json()
    assert (active["id"], active["session_id"], active["last_message"]) == (
        scene["id"], "scene-session", "The watch bell rings.",
    )


def test_list_scenes(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    client.post("/scenes", json={"character_id": char["id"], "name": "Scene 1"})
    client.post("/scenes", json={"character_id": char["id"], "name": "Scene 2"})
    response = client.get(f"/scenes/character/{char['id']}")
    assert response.status_code == 200
    assert len(response.json()) == 2


def test_only_one_active_scene_per_character(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    first = client.post("/scenes", json={"character_id": char["id"], "name": "Scene 1"}).json()
    client.post("/scenes", json={"character_id": char["id"], "name": "Scene 2"})
    assert client.get(f"/scenes/{first['id']}").json()["status"] == "ended"

    restarted = client.post(f"/scenes/{first['id']}/start").json()
    assert restarted["status"] == "active"
    assert restarted["ended_at"] is None
    statuses = {s["name"]: s["status"] for s in client.get(f"/scenes/character/{char['id']}").json()}
    assert statuses == {"Scene 1": "active", "Scene 2": "ended"}


def test_get_scene(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    create = client.post("/scenes", json={"character_id": char["id"], "name": "Tavern"}).json()
    response = client.get(f"/scenes/{create['id']}")
    assert response.status_code == 200
    assert response.json()["name"] == "Tavern"


def test_scene_not_found(client: TestClient):
    response = client.get("/scenes/nonexistent")
    assert response.status_code == 404


def test_start_and_end_scene(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    scene = client.post("/scenes", json={"character_id": char["id"], "name": "Battle"}).json()
    sid = scene["id"]

    started = client.post(f"/scenes/{sid}/start").json()
    assert started["status"] == "active"

    ended = client.post(f"/scenes/{sid}/end").json()
    assert ended["status"] == "ended"
    assert ended["ended_at"] is not None


def test_update_and_delete_scene(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    scene = client.post("/scenes", json={"character_id": char["id"], "name": "Old Name"}).json()
    updated = client.put(f"/scenes/{scene['id']}", json={"name": "New Name"}).json()
    assert updated["name"] == "New Name"
    assert client.delete(f"/scenes/{scene['id']}").status_code == 204
    assert client.get(f"/scenes/{scene['id']}").status_code == 404


def test_delete_scene_clears_message_and_memory_references(client: TestClient, db_session):
    char = client.post("/characters", json={"name": "Aric"}).json()
    scene = client.post("/scenes", json={"character_id": char["id"], "name": "Tavern"}).json()

    message = Message(
        session_id="scene-history", role="user", content="Stay a while", scene_id=scene["id"],
    )
    memory = Memory(
        character_id=char["id"], summary="Met in the tavern", scene_id=scene["id"],
    )
    db_session.add_all([message, memory])
    db_session.commit()

    assert client.delete(f"/scenes/{scene['id']}").status_code == 204
    assert client.get(f"/scenes/{scene['id']}").status_code == 404

    db_session.expire_all()
    kept_message = db_session.get(Message, message.id)
    kept_memory = db_session.get(Memory, memory.id)
    assert kept_message is not None
    assert kept_message.content == "Stay a while"
    assert kept_message.scene_id is None
    assert kept_memory is not None
    assert kept_memory.summary == "Met in the tavern"
    assert kept_memory.scene_id is None


def test_participants(client: TestClient):
    owner = client.post("/characters", json={"name": "Aric"}).json()
    other = client.post("/characters", json={"name": "Bren"}).json()
    scene = client.post("/scenes", json={"character_id": owner["id"], "name": "Council"}).json()
    sid = scene["id"]

    assert client.post(f"/scenes/{sid}/characters?character_id=missing").status_code == 404
    added = client.post(f"/scenes/{sid}/characters?character_id={other['id']}").json()
    assert added["character_ids"] == [owner["id"], other["id"]]
    names = [c["name"] for c in client.get(f"/scenes/{sid}/characters").json()]
    assert names == ["Aric", "Bren"]

    assert client.delete(f"/scenes/{sid}/characters/{owner['id']}").status_code == 400
    removed = client.delete(f"/scenes/{sid}/characters/{other['id']}").json()
    assert removed["character_ids"] == [owner["id"]]


def test_deleting_participant_removes_it_from_scenes(client: TestClient):
    owner = client.post("/characters", json={"name": "Aric"}).json()
    other = client.post("/characters", json={"name": "Bren"}).json()
    scene = client.post("/scenes", json={"character_id": owner["id"], "name": "Council"}).json()
    client.post(f"/scenes/{scene['id']}/characters?character_id={other['id']}")

    client.delete(f"/characters/{other['id']}")
    assert client.get(f"/scenes/{scene['id']}").json()["character_ids"] == [owner["id"]]


def test_chat_passes_all_scene_participants(client: TestClient):
    first = client.post("/characters", json={"name": "Aric"}).json()
    second = client.post("/characters", json={"name": "Bren"}).json()
    scene = client.post("/scenes", json={
        "character_id": first["id"], "name": "Council",
    }).json()
    client.post(f"/scenes/{scene['id']}/characters?character_id={second['id']}")

    with patch("app.routers.api.respond", new_callable=AsyncMock) as respond:
        respond.return_value = ChatResult(message="Bren answers.", character_id=second["id"], character_name="Bren")
        response = client.post("/chat", json={
            "character_id": first["id"], "scene_id": scene["id"],
            "message": "Bren, what do you think?", "target_npc": "Bren",
        })

    assert response.status_code == 200
    assert response.json()["message"] == "Bren answers."
    assert response.json()["character_name"] == "Bren"
    assert respond.await_count == 1
    characters = respond.await_args.args[0]
    assert [c.name for c in characters] == ["Aric", "Bren"]
    assert respond.await_args.kwargs["target_npc"] == "Bren"
