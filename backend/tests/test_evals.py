"""Unit tests for the offline eval harness.

These tests never call a real model or the eval runner.  The harness itself is
smoke-tested manually with `python -m evals ...`; this file covers the pure
pieces that must not regress: metrics, dataset validation and the judge's
order-swap handling.
"""
from __future__ import annotations

import math

import pytest

from app.providers.base import Provider
from app.services.classifier import INTENTS
from evals.analysis import text_features
from evals.dataset import (
    CATEGORY_TAGS,
    CLASSIFIER_INTENTS,
    load_classifier,
    load_contradictions,
    load_memory_index,
    load_pairs,
    load_retrieval,
    load_roleplay,
    validate_all,
    validate_classifier,
    validate_contradictions,
    validate_pairs,
    validate_retrieval,
    validate_roleplay,
)
from evals.gates import checks_markdown, evaluate, load_thresholds
from evals.judge import Judge
from evals.metrics import mean, ndcg_at_k, recall_at_k, reciprocal_rank
from evals.providers import FixedTemperatureProvider
from evals.report import (
    REPORT_SCHEMA_VERSION,
    prompt_fingerprint,
    run_metadata,
    text_sha256,
)


class ScriptedProvider(Provider):
    """Return scripted strings and record the calls made by the judge."""

    name = "scripted"
    model = "scripted-1"

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.calls: list[dict] = []

    async def generate(self, messages, *, max_tokens=None, temperature=None, json_mode=False,
                       response_schema=None, schema_name="response") -> str:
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


class RecordingProvider(Provider):
    name = "recording"
    model = "recording-1"

    def __init__(self):
        self.seen_temperature = None

    async def generate(self, messages, *, max_tokens=None, temperature=None, json_mode=False,
                       response_schema=None, schema_name="response") -> str:
        self.seen_temperature = temperature
        return "ok"

    async def health(self) -> bool:
        return True


def test_recall_at_k_counts_relevant_hits():
    retrieved = ["a", "b", "c", "d", "e"]
    relevant = {"b", "d"}
    assert recall_at_k(retrieved, relevant, 5) == 1.0
    assert recall_at_k(["b", "a"], relevant, 1) == pytest.approx(0.5)
    assert recall_at_k(retrieved, {"z"}, 5) == 0.0
    assert recall_at_k(retrieved, set(), 5) == 0.0


def test_reciprocal_rank_uses_first_hit():
    assert reciprocal_rank(["a", "b", "c"], {"c"}) == pytest.approx(1 / 3)
    assert reciprocal_rank(["a", "b", "c"], {"b", "c"}, k=1) == 0.0
    assert reciprocal_rank(["a", "b", "c"], {"z"}) == 0.0


def test_ndcg_at_k_matches_hand_computation():
    retrieved = ["a", "b", "c", "d", "e"]
    relevant = {"b", "d"}
    dcg = 1 / math.log2(3) + 1 / math.log2(5)
    ideal = 1 / math.log2(2) + 1 / math.log2(3)
    assert ndcg_at_k(retrieved, relevant, 5) == pytest.approx(dcg / ideal)
    assert ndcg_at_k(["b", "a"], {"b"}, 1) == pytest.approx(1.0)
    assert ndcg_at_k(retrieved, set(), 5) == 0.0


def test_mean_handles_empty_input():
    assert mean([]) == 0.0
    assert mean([1.0, 2.0, 3.0]) == pytest.approx(2.0)


def test_text_features_exposes_length_confounds():
    features = text_features('"Hello," she said. *She smiled.* "Stay."')
    assert features["chars"] > 0
    assert features["words"] > 0
    assert features["dialogue_chars"] > 0
    assert features["action_chars"] > 0
    assert 0.0 <= features["dialogue_share"] <= 1.0


def test_tracked_datasets_validate():
    results = validate_all()
    assert results == {
        "retrieval": [],
        "roleplay": [],
        "pairs": [],
        "contradictions": [],
        "classifier": [],
    }


def test_classifier_dataset_covers_every_intent():
    assert CLASSIFIER_INTENTS == INTENTS
    cases = load_classifier()
    _, characters = load_roleplay()

    assert 20 <= len(cases) <= 30
    assert {case["expected_intent"] for case in cases} == set(INTENTS)
    assert {case["character_id"] for case in cases} <= set(characters)
    assert {case["character_id"] for case in cases} == set(characters)


def test_classifier_validation_rejects_unknown_intents_and_missing_coverage():
    cases = load_classifier()
    _, characters = load_roleplay()

    cases[0]["expected_intent"] = "smalltalk"
    errors = validate_classifier(cases, characters)
    assert any("unknown expected_intent" in error for error in errors)

    cases = load_classifier()
    cases = [
        case for case in cases
        if case["expected_intent"] != "meta_gaming"
    ]
    errors = validate_classifier(cases, characters)
    assert any("at least 2 cases for 'meta_gaming'" in error for error in errors)

    cases = load_classifier()
    cases[0]["character_id"] = "char-missing"
    errors = validate_classifier(cases, characters)
    assert any("unknown character" in error for error in errors)


def test_tracked_datasets_have_expected_shape_and_tag_coverage():
    retrieval = load_retrieval()
    cases, characters = load_roleplay()
    pairs = load_pairs()

    assert len(retrieval["characters"]) == 4
    assert len(retrieval["memories"]) == 40
    assert len(retrieval["queries"]) >= 20
    assert len(retrieval["negative_queries"]) >= 1
    assert all(not query["relevant_ids"] for query in retrieval["negative_queries"])

    assert 20 <= len(cases) <= 30
    assert len(characters) == 4
    assert {case["character_id"] for case in cases} <= set(characters)
    for tag in CATEGORY_TAGS:
        assert sum(1 for case in cases if tag in case["tags"]) >= 3

    assert len(pairs) == 30
    labels = {pair["human"] for pair in pairs}
    assert labels == {"A", "B", "tie"}
    assert sum(1 for pair in pairs if pair["human"] == "A") >= 5
    assert sum(1 for pair in pairs if pair["human"] == "B") >= 5
    assert sum(1 for pair in pairs if pair["human"] == "tie") >= 3
    case_ids = {case["id"] for case in cases}
    assert {pair["case_id"] for pair in pairs} <= case_ids

    contradictions = load_contradictions()
    assert 3 <= len(contradictions) <= 8
    actions = {
        step["decision"]["action"]
        for case in contradictions
        for step in case["steps"]
    }
    assert {"ADD", "UPDATE", "DELETE", "NOOP"} <= actions


def test_retrieval_validation_rejects_duplicate_ids_and_unknown_references():
    data = load_retrieval()
    data["memories"][1]["id"] = data["memories"][0]["id"]
    assert any("duplicate memory id" in error for error in validate_retrieval(data))

    data = load_retrieval()
    data["queries"][0]["relevant_ids"] = ["missing-memory"]
    assert any("unknown memory" in error for error in validate_retrieval(data))


def test_contradiction_validation_rejects_bad_actions_and_targets():
    cases = load_contradictions()
    _, characters = load_roleplay()

    cases[0]["steps"][1]["decision"]["action"] = "MERGE"
    errors = validate_contradictions(cases, characters)
    assert any("unknown action" in error for error in errors)

    cases = load_contradictions()
    cases[0]["steps"][1]["decision"]["target_step"] = 9
    errors = validate_contradictions(cases, characters)
    assert any("target_step must point to an earlier step" in error for error in errors)

    cases = load_contradictions()
    cases[1]["character_id"] = cases[0]["character_id"]
    errors = validate_contradictions(cases, characters)
    assert any("reused across cases" in error for error in errors)


def test_roleplay_validation_rejects_unknown_tags_and_duplicates():
    cases, characters = load_roleplay()
    cases[0]["tags"] = ["bogus"]
    errors = validate_roleplay(cases, characters)
    assert any("unknown tag" in error for error in errors)

    cases, characters = load_roleplay()
    cases[1]["id"] = cases[0]["id"]
    errors = validate_roleplay(cases, characters)
    assert any("duplicate case id" in error for error in errors)

    cases, characters = load_roleplay()
    cases[0]["focus_memory_ids"] = ["missing-memory"]
    errors = validate_roleplay(cases, characters, set(load_memory_index()))
    assert any("unknown focus memory" in error for error in errors)


def test_pair_validation_rejects_bad_labels_and_duplicates():
    cases, _ = load_roleplay()
    pairs = load_pairs()
    pairs[0]["human"] = "C"
    errors = validate_pairs(pairs, cases)
    assert any("human must be A, B or tie" in error for error in errors)

    pairs = load_pairs()
    pairs[1]["id"] = pairs[0]["id"]
    errors = validate_pairs(pairs, cases)
    assert any("duplicate pair id" in error for error in errors)


def _case() -> tuple[dict, dict]:
    cases, characters = load_roleplay()
    return cases[0], characters[cases[0]["character_id"]]


@pytest.mark.asyncio
async def test_judge_treats_consistent_order_swap_as_the_same_winner():
    case, character = _case()
    provider = ScriptedProvider([
        '{"winner": "A", "rationale": "A is better"}',
        '{"winner": "B", "rationale": "The same reply is still better"}',
    ])
    judge = Judge(provider, max_retries=0)

    result = await judge.compare(case, character, "reply A", "reply B")

    assert result["winner"] == "A"
    assert result["order_consistent"] is True
    assert result["first_winner"] == "A"
    assert result["second_winner"] == "B"
    assert len(provider.calls) == 2
    assert provider.calls[0]["temperature"] == 0.0
    assert provider.calls[0]["json_mode"] is True


@pytest.mark.asyncio
async def test_judge_downgrades_inconsistent_order_swap_to_tie():
    case, character = _case()
    provider = ScriptedProvider([
        '{"winner": "A", "rationale": "A is better"}',
        '{"winner": "A", "rationale": "The first reply is better"}',
    ])
    judge = Judge(provider, max_retries=0)

    result = await judge.compare(case, character, "reply A", "reply B")

    assert result["winner"] == "tie"
    assert result["order_consistent"] is False
    assert result["first_winner"] == "A"
    assert result["second_winner"] == "A"


@pytest.mark.asyncio
async def test_judge_keeps_tie_when_both_orders_tie():
    case, character = _case()
    provider = ScriptedProvider([
        '{"winner": "tie", "rationale": "Equal"}',
        '{"winner": "tie", "rationale": "Still equal"}',
    ])
    judge = Judge(provider, max_retries=0)

    result = await judge.compare(case, character, "reply A", "reply B")

    assert result["winner"] == "tie"
    assert result["order_consistent"] is True


@pytest.mark.asyncio
async def test_judge_reports_parse_failure_without_a_winner():
    case, character = _case()
    provider = ScriptedProvider(["not json", "still not json"])
    judge = Judge(provider, max_retries=0)

    result = await judge.compare(case, character, "reply A", "reply B")

    assert result["winner"] is None
    assert result["order_consistent"] is False
    assert result["attempts_first"] == 1


@pytest.mark.asyncio
async def test_judge_parses_rubric_scores():
    case, character = _case()
    provider = ScriptedProvider([
        '{"consistency": 4, "knowledge": 5, "engagement": 3, "style": 4, "rationale": "Solid"}',
    ])
    judge = Judge(provider, max_retries=0)

    score, meta = await judge.score(case, character, "A reply")

    assert score is not None
    assert score.consistency == 4
    assert score.knowledge == 5
    assert score.engagement == 3
    assert score.style == 4
    assert meta["attempts"] == 1


@pytest.mark.asyncio
async def test_fixed_temperature_provider_forces_eval_temperature():
    inner = RecordingProvider()
    provider = FixedTemperatureProvider(inner, temperature=0.0)

    await provider.generate([{"role": "user", "content": "hi"}], temperature=0.9)

    assert inner.seen_temperature == 0.0
    assert provider.name == "recording"
    assert provider.model == "recording-1"


def test_thresholds_are_versioned_and_complete():
    thresholds = load_thresholds()

    assert thresholds["schema_version"] == 1
    for section in ("retrieval", "contradictions", "classifier", "roleplay", "judge", "voice"):
        assert section in thresholds


def test_retrieval_gate_passes_at_the_floor_and_fails_below_it():
    payload = {
        "kind": "retrieval",
        "embedding_mode": "real",
        "metrics": {"recall@5": 0.964, "mrr": 0.964, "ndcg@5": 0.964},
    }

    checks = evaluate(payload)
    assert checks["status"] == "passed"
    assert len(checks["checks"]) == 3

    payload["metrics"]["recall@5"] = 0.9
    checks = evaluate(payload)
    assert checks["status"] == "failed"
    assert [check["name"] for check in checks["checks"] if not check["passed"]] == [
        "retrieval/recall@5"
    ]


def test_retrieval_gate_skips_fake_embeddings():
    payload = {
        "kind": "retrieval",
        "embedding_mode": "fake",
        "metrics": {"recall@5": 0.1, "mrr": 0.1, "ndcg@5": 0.1},
    }

    checks = evaluate(payload)

    assert checks["status"] == "skipped"
    assert "fake" in checks["skipped_reason"]
    assert checks["checks"] == []


def test_scripted_contradiction_gate_requires_every_case():
    rows = [
        {"passed": True, "current_ok": True, "superseded_hidden": True}
        for _ in range(4)
    ]
    payload = {"suite": "contradictions", "mode": "scripted", "cases": rows}

    assert evaluate(payload)["status"] == "passed"

    rows[2]["superseded_hidden"] = False
    checks = evaluate(payload)
    assert checks["status"] == "failed"
    assert [check["name"] for check in checks["checks"] if not check["passed"]] == [
        "scripted/superseded_hidden_rate"
    ]


def test_classifier_gate_fails_on_one_json_failure():
    payload = {
        "kind": "classifier",
        "metrics": {"json_final_failures": 0, "accuracy": 0.6},
    }
    assert evaluate(payload)["status"] == "passed"

    payload["metrics"]["json_final_failures"] = 1
    checks = evaluate(payload)
    assert checks["status"] == "failed"
    assert any(check["name"] == "classifier/json_final_failures" for check in checks["checks"])


def test_judge_gate_skips_agreement_without_human_labels():
    payload = {
        "kind": "judge",
        "metrics": {"order_consistency": 0.9, "agreement": None},
    }

    checks = evaluate(payload)

    assert checks["status"] == "passed"
    agreement = next(check for check in checks["checks"] if check["name"] == "judge/agreement")
    assert agreement["passed"] is None
    assert "no human labels" in agreement["detail"]


def test_voice_gate_applies_the_name_floor_only_to_prompt_on():
    payload = {
        "kind": "voice",
        "summary": {
            "small": {
                "off": {"wer": 0.05, "name_error_rate": 0.02},
                "on": {"wer": 0.05, "name_error_rate": 0.0},
            }
        },
    }

    checks = evaluate(payload)
    assert checks["status"] == "passed"
    names = [check for check in checks["checks"] if "name_error_rate" in check["name"]]
    assert [check["name"] for check in names] == ["small/on/name_error_rate"]

    payload["summary"]["small"]["on"]["name_error_rate"] = 0.02
    assert evaluate(payload)["status"] == "failed"


def test_gate_skips_a_limited_run():
    payload = {
        "kind": "retrieval",
        "run": {"suite": "retrieval", "config": {"limit": 3}},
        "embedding_mode": "real",
        "metrics": {"recall@5": 0.1, "mrr": 0.1, "ndcg@5": 0.1},
    }

    checks = evaluate(payload)

    assert checks["status"] == "skipped"
    assert "limit=3" in checks["skipped_reason"]
    assert checks["checks"] == []


def test_roleplay_gate_uses_the_deterministic_rate():
    payload = {
        "kind": "roleplay",
        "deterministic": {"passed": 8, "total": 14, "rate": 8 / 14},
    }
    assert evaluate(payload)["status"] == "passed"

    payload["deterministic"] = {"passed": 7, "total": 14, "rate": 0.5}
    checks = evaluate(payload)
    assert checks["status"] == "failed"
    assert checks["checks"][0]["name"] == "roleplay/deterministic_rate"


def test_run_metadata_records_reproducibility_fields():
    metadata = run_metadata(
        suite="classifier",
        dataset="classifier.jsonl",
        dataset_sha256=text_sha256("dataset"),
        provider="ollama",
        model="qwen2.5:7b",
        prompt_version="classifier-v1",
        prompt_sha256=text_sha256("prompt"),
        config={"temperature": 0.0},
    )

    assert metadata["schema_version"] == REPORT_SCHEMA_VERSION
    assert metadata["provider"] == "ollama"
    assert metadata["model"] == "qwen2.5:7b"
    assert metadata["prompt_sha256"] == text_sha256("prompt")
    assert metadata["config"] == {"temperature": 0.0}
    assert metadata["git_commit"]


def test_prompt_fingerprint_is_stable_and_covers_sources():
    first = prompt_fingerprint()
    second = prompt_fingerprint()

    assert first == second
    assert len(first["sha256"]) == 64
    assert first["sources"]
    assert all(len(digest) == 64 for digest in first["sources"].values())


def test_checks_markdown_marks_failures():
    payload = {
        "kind": "retrieval",
        "embedding_mode": "real",
        "metrics": {"recall@5": 0.5, "mrr": 1.0, "ndcg@5": 1.0},
    }

    rendered = checks_markdown(evaluate(payload))

    assert "**FAIL**" in rendered
    assert "retrieval/recall@5" in rendered


def test_voice_latency_suite_parses_and_renders():
    from evals.cli import build_parser
    from evals.voice_latency import LATENCY_LINES, _markdown

    args = build_parser().parse_args(["run", "voice-latency", "--repeats", "1"])
    assert args.suite == "voice-latency"
    assert args.repeats == 1
    assert set(LATENCY_LINES) == {"short", "medium", "multi", "long"}

    rendered = _markdown(
        {
            "summary": {
                "voice": "en_US-lessac-medium",
                "repeats": 3,
                "cold_load_ms": 2500.0,
                "stream_first_chunk_ms": 425.0,
                "blob_total_ms": 1043.0,
            },
            "lines": {
                "short": {
                    "chars": 19,
                    "audio_seconds": 1.4,
                    "stream_first_chunk_ms": 250.0,
                    "stream_total_ms": 250.0,
                    "blob_total_ms": 233.0,
                    "realtime_factor": 0.18,
                }
            },
        }
    )
    assert "First stream chunk" in rendered
    assert "en_US-lessac-medium" in rendered
