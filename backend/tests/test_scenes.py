from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient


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
    assert data["id"] is not None


def test_list_scenes(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    client.post("/scenes", json={"character_id": char["id"], "name": "Scene 1"})
    client.post("/scenes", json={"character_id": char["id"], "name": "Scene 2"})
    response = client.get(f"/scenes/character/{char['id']}")
    assert response.status_code == 200
    assert len(response.json()) == 2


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


def test_update_scene(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    scene = client.post("/scenes", json={"character_id": char["id"], "name": "Old Name"}).json()
    updated = client.put(f"/scenes/{scene['id']}", json={"name": "New Name"}).json()
    assert updated["name"] == "New Name"


def test_chat_uses_group_handler_for_multi_character_scene(client: TestClient):
    first = client.post("/characters", json={"name": "Aric"}).json()
    second = client.post("/characters", json={"name": "Bren"}).json()
    scene = client.post("/scenes", json={
        "character_id": first["id"], "name": "Council",
    }).json()
    client.post(f"/scenes/{scene['id']}/characters?character_id={second['id']}")

    with patch("app.routers.api.group_chat.chat_in_scene", new_callable=AsyncMock) as group_chat:
        group_chat.return_value = "Bren answers."
        response = client.post("/chat", json={
            "character_id": first["id"], "scene_id": scene["id"],
            "message": "Bren, what do you think?", "target_npc": "Bren",
        })

    assert response.status_code == 200
    assert response.json()["message"] == "Bren answers."
    assert group_chat.await_count == 1
    assert group_chat.await_args.kwargs["target_npc"] == "Bren"
