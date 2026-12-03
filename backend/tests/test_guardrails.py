"""P1-4: input/output policy, deterministic sensitive-data scan, fail-closed."""
import logging

import pytest
from pydantic import ValidationError

from app.models.character import Character
from app.schemas.character import CharacterCreate
from app.schemas.guardrails import GuardrailsConfig
from app.services.character import CharacterService
from app.services.classifier import intent_classifier
from app.services.convincing import convincing_engine
from app.services.extraction import extraction_service
from app.services.guardrail_policy import (
    GUARDRAIL_VERSION,
    redact_text,
    scan_text,
)
from app.services.inference import chat_with_character
from app.services.validator import response_validator
from tests.conftest import FakeProvider


def make_char(db, name="Aric", **kwargs) -> Character:
    return CharacterService(db).create(CharacterCreate(name=name, **kwargs))


def test_default_policy_preserves_existing_blocking_and_is_explicitly_fail_open():
    config = GuardrailsConfig()
    assert config.fail_closed is False
    assert config.pii_action == "redact"
    # `out_of_scope` and `meta_gaming` still get classified and logged, but a
    # wrong call must not replace the character's reply by default.
    assert config.block_out_of_scope is False
    assert config.block_meta_gaming is False
    assert set(config.input_categories) == {
        "out_of_scope", "meta_gaming", "ooc_question", "derail_attempt",
        "pii", "secret",
    }
    assert set(config.output_categories) == {"ooc", "private_data", "pii", "secret"}
    assert config.custom_patterns == []


def test_unknown_categories_are_rejected_and_duplicates_are_removed():
    with pytest.raises(ValidationError):
        GuardrailsConfig(input_categories=["abuse"])
    with pytest.raises(ValidationError):
        GuardrailsConfig(output_categories=["illegal"])

    config = GuardrailsConfig(
        input_categories=["meta_gaming", "meta_gaming", "pii"],
        output_categories=["ooc", "ooc"],
    )
    assert config.input_categories == ["meta_gaming", "pii"]
    assert config.output_categories == ["ooc"]


def test_scan_detects_email_phone_and_api_key_without_keeping_text():
    text = (
        "Mail ada@example.com or call +1 555-123-4567. "
        "Use sk-proj-abcdefghijklmnopqrstuvwxyz123456."
    )
    findings = scan_text(text, {"pii", "secret"})

    assert {finding.category for finding in findings} == {"pii", "secret"}
    redacted = redact_text(text, findings)
    assert "ada@example.com" not in redacted
    assert "555-123-4567" not in redacted
    assert "abcdefghijklmnopqrstuvwxyz" not in redacted
    assert redacted.count("[REDACTED:pii]") == 2
    assert "[REDACTED:secret]" in redacted


def test_scan_does_not_treat_machine_ids_or_invoices_as_phones():
    text = (
        "doc=19f0c8be-9141-4277-95a4-571bbe4ad7dc "
        "Invoice 2024-0001 is due. Call 555-1234."
    )
    findings = scan_text(text, {"pii"})

    assert [text[finding.start:finding.end] for finding in findings] == ["555-1234"]
    assert "19f0c8be-9141-4277-95a4-571bbe4ad7dc" in redact_text(text, findings)


def test_scan_respects_categories_and_custom_patterns(caplog):
    text = "Badge EMP-12345 is active."
    assert scan_text(text, {"pii"}) == []

    findings = scan_text(text, {"secret"}, custom_patterns=[r"\bEMP-\d{5}\b"])
    assert [finding.rule for finding in findings] == ["custom_1"]
    assert "EMP-12345" not in redact_text(text, findings)

    with caplog.at_level(logging.WARNING, logger="app.services.guardrail_policy"):
        assert scan_text(text, {"secret"}, custom_patterns=["("]) == []
    assert "invalid guardrail custom_patterns" in caplog.text


async def test_classifier_prompt_redacts_pii(fake_provider):
    result = await intent_classifier.classify(
        Character(name="Aric"), "Write to ada@example.com about the gate.", fake_provider,
    )

    prompt = fake_provider.calls[0][1][0]["content"]
    assert result.intent == "in_character"
    assert "ada@example.com" not in prompt
    assert "[REDACTED:pii]" in prompt


async def test_convincing_prompt_redacts_pii(fake_provider):
    await convincing_engine.evaluate(
        Character(name="Aric"), "Mail ada@example.com the proof.", fake_provider,
    )

    prompt = fake_provider.calls[0][1][0]["content"]
    assert "ada@example.com" not in prompt
    assert "[REDACTED:pii]" in prompt


async def test_extraction_prompt_redacts_pii_and_can_block_it(db_session):
    aric = make_char(db_session)
    provider = FakeProvider()
    exchange = [
        {"role": "user", "content": "Mail ada@example.com about the gate."},
        {"role": "assistant", "content": "I will."},
    ]

    await extraction_service.extract(aric, exchange, provider, db_session)
    prompt = provider.calls[0][1][0]["content"]
    assert "ada@example.com" not in prompt
    assert "[REDACTED:pii]" in prompt

    blocking = FakeProvider()
    blocked_char = make_char(
        db_session, name="Bren", guardrails_config={"pii_action": "block"},
    )
    stored = await extraction_service.extract(
        blocked_char, exchange, blocking, db_session,
    )
    assert stored == []
    assert blocking.calls == []


async def test_chat_redacts_input_in_every_provider_prompt_and_logs_category(
    db_session, caplog,
):
    aric = make_char(db_session)
    provider = FakeProvider(reply="I will remember that.")

    with caplog.at_level(logging.INFO, logger="app.services.guardrail_policy"):
        result = await chat_with_character(
            aric, "pii-input", "Reach me at ada@example.com. Hello.",
            db=db_session, provider=provider,
        )

    for _kind, messages in provider.calls:
        prompt = "\n".join(message.get("content", "") for message in messages)
        assert "ada@example.com" not in prompt
    assert result.message == "I will remember that."
    assert "category=pii" in caplog.text
    assert f"version={GUARDRAIL_VERSION}" in caplog.text
    assert "confidence=1.00" in caplog.text
    assert "stage=reply_prompt" in caplog.text


async def test_pii_block_action_stops_the_turn_before_any_model_call(db_session):
    aric = make_char(db_session, guardrails_config={"pii_action": "block"})
    provider = FakeProvider()

    result = await chat_with_character(
        aric, "pii-block", "Mail ada@example.com", db=db_session, provider=provider,
    )

    assert provider.calls == []
    assert result.message == "Let's leave that aside for now."


async def test_output_pii_is_redacted_before_validation_and_storage(db_session, caplog):
    aric = make_char(db_session)
    provider = FakeProvider(reply="Send word to ada@example.com at dusk.")

    with caplog.at_level(logging.INFO, logger="app.services.guardrail_policy"):
        result = await chat_with_character(
            aric, "pii-output", "Hello", db=db_session, provider=provider,
        )

    assert result.message == "Send word to [REDACTED:pii] at dusk."
    assert "ada@example.com" not in caplog.text
    assert "stage=reply" in caplog.text
    validator_prompt = [
        messages for kind, messages in provider.calls if kind == "validate"
    ][0][0]["content"]
    assert "ada@example.com" not in validator_prompt
    assert "[REDACTED:pii]" in validator_prompt


async def test_output_block_action_replaces_a_leaky_reply(db_session):
    aric = make_char(db_session, guardrails_config={"pii_action": "block"})
    provider = FakeProvider(reply="The key is sk-proj-abcdefghijklmnopqrstuvwxyz123456.")

    result = await chat_with_character(
        aric, "secret-output", "Hello", db=db_session, provider=provider,
    )

    assert result.message == "Let's leave that aside for now."
    assert "validate" not in provider.kinds()


async def test_fail_closed_blocks_when_the_validator_is_unavailable(db_session):
    lenient_provider = FakeProvider(reply="A reply.")
    lenient_provider.responses["validate"] = RuntimeError("down")
    lenient = await chat_with_character(
        make_char(db_session), "fc-lenient", "Hello",
        db=db_session, provider=lenient_provider,
    )
    assert lenient.message == "A reply."

    strict_provider = FakeProvider(reply="A reply.")
    strict_provider.responses["validate"] = RuntimeError("down")
    strict = await chat_with_character(
        make_char(db_session, guardrails_config={"fail_closed": True, "strictness": 3}),
        "fc-strict", "Hello", db=db_session, provider=strict_provider,
    )
    assert strict.message == "Let me think about that..."


async def test_validator_fail_closed_flag_sets_a_category(fake_provider):
    fake_provider.responses["validate"] = RuntimeError("down")
    result = await response_validator.validate(
        Character(name="A"), "text", fake_provider, strictness=3, fail_closed=True,
    )

    assert result.passed is False
    assert result.category == "ooc"
    assert result.safe_fallback


async def test_output_category_allowlist_controls_replacement(db_session, caplog):
    validation = {
        "passed": False,
        "issues": ["hateful content"],
        "safe_fallback": "I will not say that.",
        "category": "hate",
        "confidence": 0.8,
    }
    with caplog.at_level(logging.INFO, logger="app.services.guardrail_policy"):
        default_provider = FakeProvider(reply="A harsh reply.", validate=validation)
        default = await chat_with_character(
            make_char(db_session), "category-default", "Hello",
            db=db_session, provider=default_provider,
        )
        assert default.message == "A harsh reply."

        selected_provider = FakeProvider(reply="A harsh reply.", validate=validation)
        selected = await chat_with_character(
            make_char(
                db_session,
                guardrails_config={"output_categories": ["ooc", "hate"]},
            ),
            "category-selected", "Hello", db=db_session, provider=selected_provider,
        )
        assert selected.message == "I will not say that."

    assert "category=hate" in caplog.text
    assert "action=allowed" in caplog.text
    assert "action=replaced" in caplog.text
