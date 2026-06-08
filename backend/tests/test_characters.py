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
