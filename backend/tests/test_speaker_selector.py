from app.services.speaker_selector import speaker_selector
from app.models.character import Character


def test_name_mention():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = speaker_selector.decide("Hello Baldo!", [c1, c2])
    assert result is not None
    assert result.id == "id2"


def test_target_npc():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = speaker_selector.decide("Hello!", [c1, c2], target_npc="id1")
    assert result.id == "id1"


def test_target_npc_by_name():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = speaker_selector.decide("Hello!", [c1, c2], target_npc="Baldo")
    assert result.id == "id2"


def test_last_speaker():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = speaker_selector.decide("Hello!", [c1, c2], last_speaker_id="id1")
    assert result.id == "id1"


def test_default_to_first():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Baldo", id="id2")
    result = speaker_selector.decide("Hello!", [c1, c2])
    assert result.id == "id1"


def test_empty_candidates():
    result = speaker_selector.decide("Hello!", [])
    assert result is None


def test_single_candidate():
    c = Character(name="Aric", id="id1")
    result = speaker_selector.decide("Hello!", [c], target_npc="nonexistent")
    assert result.id == "id1"


def test_name_match_is_whole_word():
    c1 = Character(name="Al", id="id1")
    c2 = Character(name="Bren", id="id2")
    result = speaker_selector.decide("I also think so", [c1, c2], last_speaker_id="id2")
    assert result.id == "id2"


def test_target_npc_exact_name_beats_substring():
    c1 = Character(name="Annabeth", id="id1")
    c2 = Character(name="Ann", id="id2")
    result = speaker_selector.decide("Hi", [c1, c2], target_npc="ann")
    assert result.id == "id2"


def test_part_of_name_addresses_unique_character():
    c1 = Character(name="Captain Aric", id="id1")
    c2 = Character(name="Bren", id="id2")
    assert speaker_selector.decide("Aric, report!", [c2, c1]).id == "id1"


def test_shared_name_word_is_ambiguous():
    c1 = Character(name="Captain Aric", id="id1")
    c2 = Character(name="Captain Bren", id="id2")
    assert speaker_selector.decide("Captain, report!", [c1, c2], last_speaker_id="id2").id == "id2"
