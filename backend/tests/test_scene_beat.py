"""P1-5 scene-beat termination and the over-helpfulness directive."""
from app.models.character import Character
from app.schemas.character import CharacterCreate
from app.services.character import CharacterService
from app.services.inference import build_prompt_stack, chat_with_character, respond
from app.services.scene_beat import SceneBeat
from tests.conftest import FakeProvider


def make_char(db, name="Aric", **kwargs) -> Character:
    return CharacterService(db).create(CharacterCreate(name=name, **kwargs))


def test_statement_does_not_end_a_beat():
    beat = SceneBeat(max_turns=4)

    decision = beat.record("I will guard the gate.")

    assert decision.complete is False
    assert decision.reason == ""
    assert decision.turns == 1


def test_question_ends_a_beat_even_with_trailing_quotes():
    beat = SceneBeat(max_turns=4)

    decision = beat.record('"Who goes there?"')

    assert decision.complete is True
    assert decision.reason == "question"
    assert decision.turns == 1


def test_scene_change_ends_a_beat():
    beat = SceneBeat(max_turns=4)

    decision = beat.record("The scene shifts.", scene_changed=True)

    assert decision.complete is True
    assert decision.reason == "scene_change"


def test_max_turns_ends_a_beat():
    beat = SceneBeat(max_turns=2)

    first = beat.record("First statement.")
    second = beat.record("Second statement.")

    assert first.complete is False
    assert second.complete is True
    assert second.reason == "max_turns"
    assert second.turns == 2


async def test_two_npc_beat_ends_on_the_second_npcs_question(db_session):
    aric = make_char(db_session)
    bren = make_char(db_session, name="Bren")
    provider = FakeProvider(reply="I will guard the gate.")
    beat = SceneBeat(max_turns=4)

    first = await chat_with_character(
        aric, "beat-scene", "Aric, take the gate.", db=db_session,
        provider=provider, beat=beat,
    )

    provider.reply = '"Who goes there?"'
    second = await chat_with_character(
        bren, "beat-scene", "Bren, who is there?", db=db_session,
        provider=provider, beat=beat,
    )

    assert first.beat_complete is False
    assert second.beat_complete is True
    assert second.termination_reason == "question"
    assert second.beat_turns == 2


async def test_scene_command_ends_the_beat(db_session, fake_provider):
    aric = make_char(db_session)

    result = await respond(
        [aric], "beat-command", "/scene set Mill A dusty mill", db=db_session,
        provider=fake_provider,
    )

    assert result.command_type == "scene"
    assert result.beat_complete is True
    assert result.termination_reason == "scene_change"


async def test_group_reply_reports_why_the_speaker_was_chosen(db_session):
    aric = make_char(db_session)
    bren = make_char(db_session, name="Bren")
    provider = FakeProvider(reply="Bren answers.")

    result = await respond(
        [aric, bren], "beat-speaker", "Bren, what do you think?", db=db_session,
        provider=provider,
    )

    assert result.character_id == bren.id
    assert result.speaker_reason == "name mention"


async def test_persona_goal_is_rendered_and_kept_as_untrusted_data(db_session):
    aric = make_char(
        db_session,
        personality={"goal": "Recover the stolen ledger before dusk."},
    )

    prompt = await build_prompt_stack(aric, "goal-scene")

    persona = prompt[0]["content"]
    assert "Goal: Recover the stolen ledger before dusk." in persona
    assert "Pursue your goal even when the player disagrees" in persona
    assert "<<<UNTRUSTED character sheet>>>" in persona
