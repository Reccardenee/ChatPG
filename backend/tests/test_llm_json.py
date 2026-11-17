import json

import pytest

from app.config import settings
from app.providers.base import Provider
from app.providers.json_schema import inline_refs, openai_strict_schema
from app.services.classifier import IntentResult
from app.services.extraction import ExtractionResponse
from app.services.llm_json import (
    generate_json,
    parse_model_detailed,
    response_schema_for,
    stats,
)


class ScriptedProvider(Provider):
    name = "scripted"

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.calls: list[dict] = []

    async def generate(
        self,
        messages,
        *,
        max_tokens=None,
        temperature=None,
        json_mode=False,
        response_schema=None,
        schema_name="response",
    ) -> str:
        self.calls.append({
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "json_mode": json_mode,
            "response_schema": response_schema,
            "schema_name": schema_name,
        })
        if not self.replies:
            raise AssertionError("ScriptedProvider ran out of replies")
        return self.replies.pop(0)

    async def health(self) -> bool:
        return True


def test_response_schema_inlines_nested_models():
    schema = response_schema_for(ExtractionResponse)
    assert "$defs" not in schema
    assert "$ref" not in json.dumps(schema)
    item = schema["properties"]["memories"]["items"]
    assert {"action", "summary", "importance"} <= set(item["properties"])
    assert item["additionalProperties"] is False


def test_inline_refs_leaves_unresolved_references_alone():
    schema = {"$defs": {"A": {"type": "string"}}, "properties": {
        "a": {"$ref": "#/$defs/A"},
        "b": {"$ref": "#/$defs/Missing"},
    }}
    assert inline_refs(schema) == {
        "properties": {"a": {"type": "string"}, "b": {"$ref": "#/$defs/Missing"}},
    }


def test_openai_strict_schema_requires_every_field_and_drops_defaults():
    strict = openai_strict_schema(response_schema_for(IntentResult))
    assert strict["additionalProperties"] is False
    assert set(strict["required"]) == {"intent", "confidence", "explanation"}
    assert "default" not in json.dumps(strict)


def test_parse_model_detailed_reports_unknown_fields():
    parsed, error = parse_model_detailed(
        '{"intent": "in_character", "confidence": 0.9, "extra": 1}',
        IntentResult,
    )
    assert parsed is None
    assert "extra" in error


async def test_generate_json_passes_schema_and_retries_with_the_error():
    stats.reset()
    provider = ScriptedProvider([
        '{"intent": "in_character", "confidence": 0.9, "unknown": "x"}',
        '{"intent": "in_character", "confidence": 0.9, "explanation": "ok"}',
    ])

    parsed, raw = await generate_json(
        provider,
        [{"role": "user", "content": "Hello"}],
        IntentResult,
        task="classifier",
    )

    assert parsed is not None and parsed.intent == "in_character"
    assert raw.startswith('{"intent"')
    first, second = provider.calls
    assert first["json_mode"] is True
    assert first["temperature"] == 0.0
    assert first["schema_name"] == "IntentResult"
    assert first["response_schema"]["properties"]["intent"]["enum"]
    assert second["messages"][-1]["role"] == "user"
    assert "did not match" in second["messages"][-1]["content"]
    assert "intent" in second["messages"][-1]["content"]
    assert second["response_schema"] == first["response_schema"]
    assert stats.snapshot() == {
        "classifier": {
            "scripted": {"calls": 2, "retries": 1, "failures": 0},
        },
    }


async def test_generate_json_counts_final_failures():
    stats.reset()
    provider = ScriptedProvider([
        '{"unexpected": true}',
        '{"unexpected": true}',
    ])

    parsed, _raw = await generate_json(
        provider,
        [{"role": "user", "content": "Hello"}],
        IntentResult,
        task="validator",
    )

    assert parsed is None
    assert stats.snapshot() == {
        "validator": {
            "scripted": {"calls": 2, "retries": 1, "failures": 1},
        },
    }


async def test_generate_json_can_disable_the_schema(monkeypatch):
    monkeypatch.setattr(settings, "llm_json_schema_enabled", False)
    provider = ScriptedProvider([
        '{"intent": "in_character", "confidence": 0.5, "explanation": ""}',
    ])

    parsed, _raw = await generate_json(
        provider,
        [{"role": "user", "content": "Hello"}],
        IntentResult,
        task="convincing",
    )

    assert parsed is not None
    assert provider.calls[0]["response_schema"] is None
    assert provider.calls[0]["json_mode"] is True


async def test_generate_json_respects_retry_override():
    stats.reset()
    provider = ScriptedProvider(['{"unexpected": true}'])

    parsed, _raw = await generate_json(
        provider,
        [{"role": "user", "content": "Hello"}],
        IntentResult,
        task="judge",
        retries=0,
    )

    assert parsed is None
    assert len(provider.calls) == 1
    assert stats.snapshot()["judge"]["scripted"] == {
        "calls": 1, "retries": 0, "failures": 1,
    }


@pytest.mark.parametrize("reply", ["", "not json", "[{\"intent\": \"in_character\"}]"])
def test_parse_model_detailed_rejects_non_objects(reply):
    parsed, error = parse_model_detailed(reply, IntentResult)
    assert parsed is None
    assert "JSON object" in error
