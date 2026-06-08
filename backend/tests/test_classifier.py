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
