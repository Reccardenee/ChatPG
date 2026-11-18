import logging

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


def test_detailed_decision_explains_name_mention():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Bren", id="id2")

    decision = speaker_selector.decide_detailed("Bren, what do you think?", [c1, c2])

    assert decision.character.id == "id2"
    assert decision.reason == "name mention"
    assert decision.scores["id2"] > decision.scores["id1"]
    assert decision.components["id2"]["name"] == 200.0


def test_recent_silence_breaks_a_tie_without_an_addressee():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Bren", id="id2")
    history = [
        {"role": "assistant", "content": "Aric spoke.", "character_id": "id1"},
        {"role": "assistant", "content": "A narrator line.", "character_id": "ghost"},
    ]

    decision = speaker_selector.decide_detailed("Hello.", [c1, c2], history=history)

    assert decision.character.id == "id2"
    assert decision.reason == "recent silence"
    assert decision.components["id2"]["silence"] > decision.components["id1"]["silence"]


def test_topic_relevance_can_pick_an_unaddressed_candidate():
    ranger = Character(
        name="Bren", id="id1",
        personality={"description": "A forest tracker and bowyer."},
    )
    smith = Character(
        name="Aric", id="id2",
        personality={"description": "A master blacksmith at the forge."},
    )

    decision = speaker_selector.decide_detailed("Have you seen the forge?", [ranger, smith])

    assert decision.character.id == "id2"
    assert decision.reason == "topic relevance"
    assert decision.components["id2"]["topic"] > 0


def test_relationship_mention_can_pick_a_related_character():
    stranger = Character(name="Bren", id="id1")
    sibling = Character(
        name="Aric", id="id2",
        personality={"relationships": {"Elara": "sister"}},
    )

    decision = speaker_selector.decide_detailed("What did Elara say?", [stranger, sibling])

    assert decision.character.id == "id2"
    assert decision.reason == "relationship mention"
    assert decision.components["id2"]["relationship"] == 10.0


def test_partial_target_name_is_resolved_when_unique():
    c1 = Character(name="Captain Aric", id="id1")
    c2 = Character(name="Bren", id="id2")

    decision = speaker_selector.decide_detailed("Report.", [c1, c2], target_npc="Aric")

    assert decision.character.id == "id1"
    assert decision.reason == "explicit target"
    assert decision.components["id1"]["target"] == 900.0


def test_unmatched_tie_falls_back_to_scene_order():
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Bren", id="id2")

    decision = speaker_selector.decide_detailed("Hello.", [c1, c2])

    assert decision.character.id == "id1"
    assert decision.reason == "scene order fallback"


def test_selection_logs_candidate_scores_and_reason(caplog):
    c1 = Character(name="Aric", id="id1")
    c2 = Character(name="Bren", id="id2")

    with caplog.at_level(logging.INFO, logger="app.services.speaker_selector"):
        speaker_selector.decide_detailed("Bren, hello.", [c1, c2])

    assert "chosen=Bren" in caplog.text
    assert "reason=name mention" in caplog.text
    assert "scores=" in caplog.text
