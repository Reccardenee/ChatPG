from app.services.router import agent_router
from app.models.character import Character


def test_name_mention():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = agent_router.decide("Hello Baldo!", [c1, c2])
    assert result is not None
    assert result.id == "id2"


def test_target_npc():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = agent_router.decide("Hello!", [c1, c2], target_npc="id1")
    assert result.id == "id1"


def test_target_npc_by_name():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = agent_router.decide("Hello!", [c1, c2], target_npc="Baldo")
    assert result.id == "id2"


def test_last_speaker():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = agent_router.decide("Hello!", [c1, c2], last_speaker_id="id1")
    assert result.id == "id1"


def test_default_to_first():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = agent_router.decide("Hello!", [c1, c2])
    assert result.id == "id1"


def test_empty_candidates():
    result = agent_router.decide("Hello!", [])
    assert result is None


def test_single_candidate():
    c = Character(name="Aric", id="id1")
    result = agent_router.decide("Hello!", [c], target_npc="nonexistent")
    assert result.id == "id1"
