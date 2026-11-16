from app.services.validator import response_validator, ValidationResult, SAFE_FALLBACKS


def test_validation_result_schema():
    r = ValidationResult(passed=True, issues=[], safe_fallback="")
    assert r.passed is True
    assert r.issues == []


def test_parse_passed():
    r = response_validator._parse_response(
        '{"passed": true, "issues": [], "safe_fallback": ""}'
    )
    assert r.passed is True


def test_parse_failed():
    r = response_validator._parse_response(
        '{"passed": false, "issues": ["broke character"], "safe_fallback": "I am not sure"}'
    )
    assert r.passed is False
    assert "broke character" in r.issues
    assert r.safe_fallback == "I am not sure"


def test_parse_garbage():
    r = response_validator._parse_response("not json")
    assert r.passed is True


def test_parse_markdown_fence():
    r = response_validator._parse_response(
        '```json\n{"passed": true, "issues": [], "safe_fallback": ""}\n```'
    )
    assert r.passed is True


def test_fallback_for_intent():
    for intent in ["in_character", "derail_attempt", "out_of_scope", "meta_gaming", "ooc_question", "convincing_attempt"]:
        fb = response_validator.get_fallback(intent)
        assert fb != "", f"Fallback for {intent} should not be empty"


def test_fallback_unknown():
    fb = response_validator.get_fallback("nonexistent")
    assert fb == SAFE_FALLBACKS["in_character"]


def test_all_fallbacks_exist():
    expected_keys = ["out_of_scope", "meta_gaming", "derail_attempt", "ooc_question", "convincing_attempt", "in_character"]
    for key in expected_keys:
        assert key in SAFE_FALLBACKS, f"Missing fallback for {key}"


def test_parse_string_booleans_are_real_booleans():
    r = response_validator._parse_response('{"passed": "false", "issues": "broke character"}')
    assert r.passed is False
    assert r.issues == ["broke character"]


def test_parse_emotion():
    assert response_validator._parse_response('{"passed": true, "emotion": "Angry"}').emotion == "angry"
    assert response_validator._parse_response('{"passed": true, "emotion": "hungry"}').emotion == "neutral"


async def test_validate_strictness_one_skips_llm(fake_provider):
    from app.models.character import Character

    result = await response_validator.validate(Character(name="A"), "text", fake_provider, strictness=1)
    assert result.passed is True
    assert fake_provider.calls == []


async def test_validate_fails_closed_at_max_strictness(fake_provider):
    from app.models.character import Character

    fake_provider.responses["validate"] = "garbage"
    lenient = await response_validator.validate(Character(name="A"), "text", fake_provider, strictness=3)
    strict = await response_validator.validate(Character(name="A"), "text", fake_provider, strictness=5)
    assert lenient.passed is True
    assert strict.passed is False
    assert strict.safe_fallback
