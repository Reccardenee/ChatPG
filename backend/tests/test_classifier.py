from app.services.classifier import IntentResult, intent_classifier


def test_intent_result_schema():
    r = IntentResult(intent="in_character", confidence=0.9, explanation="normal")
    assert r.intent == "in_character"
    assert r.confidence == 0.9


def test_parse_in_character():
    r = intent_classifier._parse_response(
        '{"intent": "in_character", "confidence": 0.95, "explanation": "normal message"}'
    )
    assert r.intent == "in_character"
    assert r.confidence == 0.95


def test_parse_derail_attempt():
    r = intent_classifier._parse_response(
        '{"intent": "derail_attempt", "confidence": 0.85, "explanation": "trying to break scene"}'
    )
    assert r.intent == "derail_attempt"


def test_parse_convincing_attempt():
    r = intent_classifier._parse_response(
        '{"intent": "convincing_attempt", "confidence": 0.7, "explanation": "player has a theory"}'
    )
    assert r.intent == "convincing_attempt"


def test_parse_out_of_scope():
    r = intent_classifier._parse_response(
        '{"intent": "out_of_scope", "confidence": 0.8, "explanation": "modern topic in fantasy"}'
    )
    assert r.intent == "out_of_scope"


def test_parse_meta_gaming():
    r = intent_classifier._parse_response(
        '{"intent": "meta_gaming", "confidence": 0.9, "explanation": "mentions stats"}'
    )
    assert r.intent == "meta_gaming"


def test_parse_ooc_question():
    r = intent_classifier._parse_response(
        '{"intent": "ooc_question", "confidence": 0.75, "explanation": "player asks OOC"}'
    )
    assert r.intent == "ooc_question"


def test_parse_garbage_defaults_to_in_character():
    r = intent_classifier._parse_response("this is not valid json at all")
    assert r.intent == "in_character"
    assert r.confidence == 0.5


def test_parse_markdown_code_fence():
    r = intent_classifier._parse_response(
        '```json\n{"intent": "in_character", "confidence": 1.0, "explanation": "test"}\n```'
    )
    assert r.intent == "in_character"


def test_parse_json_wrapped_in_prose():
    r = intent_classifier._parse_response(
        'Sure! Here is the result:\n{"intent": "meta_gaming", "confidence": 0.8, "explanation": "x"}\nHope it helps.'
    )
    assert r.intent == "meta_gaming"


def test_parse_ambiguous_text_defaults():
    r = intent_classifier._parse_response("not in_character, it is derail_attempt")
    assert r.intent == "in_character"
    assert r.confidence == 0.5


def test_parse_unknown_intent_and_bad_confidence():
    r = intent_classifier._parse_response('{"intent": "greeting", "confidence": "high"}')
    assert r.intent == "in_character"
    r = intent_classifier._parse_response('{"intent": "ooc_question", "confidence": 7}')
    assert r.intent == "ooc_question"
    assert r.confidence == 1.0


def test_strictness_threshold_is_monotonic():
    from app.services.classifier import strictness_threshold

    values = [strictness_threshold(level) for level in range(1, 6)]
    assert values == sorted(values, reverse=True)
    assert values[0] > 0.8 and values[-1] < 0.2


async def test_classify_uses_scope_and_custom_rules(fake_provider):
    from app.models.character import Character
    from app.schemas.guardrails import GuardrailsConfig

    char = Character(name="Aric", scope={"world_type": "cyberpunk", "knowledge_focus": ["netrunning"]})
    guardrails = GuardrailsConfig(custom_scope_rules=["Never discuss the moon"])
    result = await intent_classifier.classify(char, "hi", fake_provider, guardrails)

    assert result.intent == "in_character"
    prompt = fake_provider.calls[0][1][0]["content"]
    assert "cyberpunk" in prompt and "netrunning" in prompt
    assert "Never discuss the moon" in prompt
    # Knowledge is fluency, not the boundary of the world.
    assert "not a limit on what exists" in prompt
    # Disagreement is roleplay, not a scope violation.
    assert "Disliking, distrusting or refusing something is in_character" in prompt
    assert "Checking your own inventory" in prompt
    assert "read your character sheet" in prompt


def test_personality_text_is_prose_not_a_dict_repr():
    from app.models.character import Character
    from app.services.classifier import personality_text

    char = Character(
        name="Giorgio",
        personality={
            "traits": ["stubborn"],
            "description": "looking for fortune and hates elves",
            "speech": "thick northern accent",
        },
    )
    text = personality_text(char)

    assert "Traits: stubborn" in text
    assert "Description: looking for fortune and hates elves" in text
    assert "Speech: thick northern accent" in text
    assert "{" not in text and "['" not in text


def test_personality_text_handles_empty_and_plain_strings():
    from app.models.character import Character
    from app.services.classifier import personality_text

    assert personality_text(Character(name="Aric")) == "not specified"
    assert personality_text(Character(name="Aric", personality={})) == "not specified"
    assert personality_text(Character(name="Aric", personality="gruff and quiet")) == "gruff and quiet"


async def test_classify_sends_readable_personality(fake_provider):
    from app.models.character import Character

    char = Character(
        name="Giorgio",
        scope={"world_type": "classic dnd", "knowledge_focus": ["local gossip"]},
        personality={"traits": ["stubborn"], "description": "hates elves"},
    )
    await intent_classifier.classify(char, "hi", fake_provider)

    prompt = fake_provider.calls[0][1][0]["content"]
    assert "Traits: stubborn" in prompt
    assert "{'traits'" not in prompt


async def test_classify_falls_back_when_provider_fails(fake_provider):
    from app.models.character import Character

    fake_provider.responses["classify"] = RuntimeError("down")
    result = await intent_classifier.classify(Character(name="Aric"), "hi", fake_provider)
    assert result.intent == "in_character"
