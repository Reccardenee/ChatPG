from app.services.router import agent_router
from app.models.character import Character


def test_name_not_matched_as_substring():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    # "Baldo" should NOT match "Baldoran" - word boundary prevents it
    result = agent_router.decide("Baldoran is here", [c1, c2])
    assert result.id == "id1"


def test_name_matches_with_punctuation():
    c = Character(name="Aric", id="id1")
    result = agent_router.decide("Hello, Aric!", [c])
    assert result.id == "id1"


def test_name_case_insensitive():
    c = Character(name="Aric", id="id1")
    result = agent_router.decide("hello aric", [c])
    assert result.id == "id1"


def test_name_at_start_of_message():
    c = Character(name="Aric", id="id1")
    result = agent_router.decide("Aric, help me!", [c])
    assert result.id == "id1"
