import asyncio

from fastapi.testclient import TestClient

from app.models.character import Character
from app.models.goal import CharacterGoal
from app.schemas.character import CharacterCreate
from app.schemas.goal import CharacterGoalCreate, CharacterGoalUpdate
from app.schemas.scene import SceneCreate
from app.services.character import CharacterService
from app.services.goal import GoalService
from app.services.inference import build_prompt_stack
from app.services.scene import SceneService


def make_character(db, name="Aric") -> Character:
    return CharacterService(db).create(CharacterCreate(name=name))


def test_create_list_update_and_delete_goal(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()

    created = client.post(
        f"/characters/{char['id']}/goals",
        json={"text": "Recover the stolen ledger", "priority": "high", "secret": True},
    )
    assert created.status_code == 201
    goal = created.json()
    assert goal["character_id"] == char["id"]
    assert goal["scene_id"] is None
    assert goal["priority"] == "high"
    assert goal["secret"] is True
    assert goal["status"] == "active"

    listed = client.get(f"/characters/{char['id']}/goals").json()
    assert [g["id"] for g in listed] == [goal["id"]]

    updated = client.patch(f"/goals/{goal['id']}", json={"status": "achieved"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "achieved"

    assert client.get(f"/characters/{char['id']}/goals").json() == []
    inactive = client.get(
        f"/characters/{char['id']}/goals", params={"include_inactive": "true"}
    ).json()
    assert inactive[0]["status"] == "achieved"

    assert client.delete(f"/goals/{goal['id']}").status_code == 204
    assert client.delete(f"/goals/{goal['id']}").status_code == 404


def test_goal_validation(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    scene = client.post(
        "/scenes", json={"character_id": char["id"], "name": "Tavern"}
    ).json()
    other = client.post("/characters", json={"name": "Bella"}).json()

    assert client.get("/characters/missing/goals").status_code == 404
    assert (
        client.post("/characters/missing/goals", json={"text": "x"}).status_code
        == 404
    )
    assert (
        client.post(f"/characters/{char['id']}/goals", json={"text": "  "}).status_code
        == 422
    )
    assert (
        client.post(
            f"/characters/{char['id']}/goals",
            json={"text": "x", "priority": "urgent"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/characters/{char['id']}/goals",
            json={"text": "x", "scene_id": "missing"},
        ).status_code
        == 400
    )
    # Bella exists but is not in Aric's scene.
    assert (
        client.post(
            f"/characters/{other['id']}/goals",
            json={"text": "x", "scene_id": scene["id"]},
        ).status_code
        == 400
    )


def test_scene_goals_are_filtered_by_scene(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    first = client.post("/scenes", json={"character_id": char["id"], "name": "One"}).json()
    second = client.post("/scenes", json={"character_id": char["id"], "name": "Two"}).json()

    persistent = client.post(
        f"/characters/{char['id']}/goals", json={"text": "lasting aim"}
    ).json()
    scene_goal = client.post(
        f"/characters/{char['id']}/goals",
        json={"text": "scene aim", "scene_id": first["id"]},
    ).json()

    in_first = client.get(
        f"/characters/{char['id']}/goals", params={"scene_id": first["id"]}
    ).json()
    assert {g["id"] for g in in_first} == {persistent["id"], scene_goal["id"]}

    in_second = client.get(
        f"/characters/{char['id']}/goals", params={"scene_id": second["id"]}
    ).json()
    assert [g["id"] for g in in_second] == [persistent["id"]]

    all_goals = client.get(f"/characters/{char['id']}/goals").json()
    assert {g["id"] for g in all_goals} == {persistent["id"], scene_goal["id"]}


def test_deleting_a_scene_deletes_only_its_goals(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    scene = client.post(
        "/scenes", json={"character_id": char["id"], "name": "Ephemeral"}
    ).json()
    persistent = client.post(
        f"/characters/{char['id']}/goals", json={"text": "lasting aim"}
    ).json()
    client.post(
        f"/characters/{char['id']}/goals",
        json={"text": "scene aim", "scene_id": scene["id"]},
    )

    assert client.delete(f"/scenes/{scene['id']}").status_code == 204

    remaining = client.get(f"/characters/{char['id']}/goals").json()
    assert [g["id"] for g in remaining] == [persistent["id"]]


def test_deleting_a_character_deletes_its_goals(client: TestClient):
    char = client.post("/characters", json={"name": "Aric"}).json()
    client.post(f"/characters/{char['id']}/goals", json={"text": "lasting aim"})

    assert client.delete(f"/characters/{char['id']}").status_code == 204
    assert client.get("/characters").json() == []


def test_prompt_includes_active_goals_and_marks_private_ones(db_session):
    char = make_character(db_session)
    # Use the services directly: these assertions are about prompt composition.
    scene_row = SceneService(db_session).create(
        SceneCreate(character_id=char.id, name="Tavern", description="A smoky room.")
    )
    GoalService(db_session).create(
        char.id,
        CharacterGoalCreate(
            text="Recover the stolen ledger", priority="high", secret=True
        ),
    )
    GoalService(db_session).create(
        char.id,
        CharacterGoalCreate(
            text="Keep the ferryman talking",
            scene_id=scene_row.id,
            priority="normal",
            secret=False,
        ),
    )
    achieved = GoalService(db_session).create(
        char.id, CharacterGoalCreate(text="Buy a new cloak")
    )
    GoalService(db_session).update(
        achieved.id, CharacterGoalUpdate(status="achieved")
    )

    prompt = asyncio.run(
        build_prompt_stack(char, "goal-session", db=db_session, scene_id=scene_row.id)
    )

    system = prompt[0]["content"]
    assert "<<<UNTRUSTED character goals>>>" in system
    assert "[lasting, high, private] Recover the stolen ledger" in system
    assert "[scene, normal] Keep the ferryman talking" in system
    assert "Buy a new cloak" not in system
    assert "Never state a private goal verbatim" in system


def test_persistent_goals_apply_without_a_scene(db_session):
    char = make_character(db_session)
    GoalService(db_session).create(
        char.id, CharacterGoalCreate(text="Find the north gate", secret=False)
    )

    prompt = asyncio.run(build_prompt_stack(char, "goal-session", db=db_session))

    system = prompt[0]["content"]
    assert "[lasting, normal] Find the north gate" in system
    assert db_session.query(CharacterGoal).count() == 1
