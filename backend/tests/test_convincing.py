from app.services.convincing import convincing_engine, ConvincingResult, DIFFICULTY_PROMPTS


def test_schema():
    r = ConvincingResult(outcome="accepted", response_directive="Agree", belief_updated=True)
    assert r.outcome == "accepted"
    assert r.belief_updated is True


def test_parse_accepted():
    r = convincing_engine._parse_response(
        '{"outcome": "accepted", "response_directive": "Agree with player", "belief_updated": true}'
    )
    assert r.outcome == "accepted"
    assert r.belief_updated is True


def test_parse_dismissed():
    r = convincing_engine._parse_response(
        '{"outcome": "dismissed", "response_directive": "Politely disagree", "belief_updated": false}'
    )
    assert r.outcome == "dismissed"


def test_parse_doubt():
    r = convincing_engine._parse_response(
        '{"outcome": "doubt", "response_directive": "Ask for proof", "belief_updated": false}'
    )
    assert r.outcome == "doubt"


def test_parse_invalid_outcome():
    r = convincing_engine._parse_response(
        '{"outcome": "invalid", "response_directive": "", "belief_updated": false}'
    )
    assert r.outcome == "doubt"


def test_parse_garbage():
    r = convincing_engine._parse_response("not json")
    assert r.outcome == "doubt"


def test_parse_text_fallback():
    r = convincing_engine._parse_response("The outcome is accepted, the player is convincing")
    assert r.outcome == "accepted"


def test_difficulty_levels_exist():
    assert "easy" in DIFFICULTY_PROMPTS
    assert "medium" in DIFFICULTY_PROMPTS
    assert "hard" in DIFFICULTY_PROMPTS


def test_parse_negated_text_is_not_accepted():
    r = convincing_engine._parse_response("The claim is not accepted by the guard")
    assert r.outcome == "doubt"


def test_parse_string_boolean():
    r = convincing_engine._parse_response('{"outcome": "accepted", "belief_updated": "false"}')
    assert r.belief_updated is False


async def test_evaluate_includes_difficulty(fake_provider):
    from app.models.character import Character

    result = await convincing_engine.evaluate(Character(name="Aric"), "The king is a lich!", fake_provider, "hard")
    assert result.outcome == "accepted"
    assert DIFFICULTY_PROMPTS["hard"] in fake_provider.calls[0][1][0]["content"]
