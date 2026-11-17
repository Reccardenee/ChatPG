"""Dataset loading and validation for the offline evals.

The datasets are small, tracked JSON/JSONL files under `evals/datasets/`.
They are synthetic: no real session text and no secrets belong here.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

DATASET_DIR = Path(__file__).resolve().parent / "datasets"

CATEGORY_TAGS = ("memory", "unknown", "style", "continuity", "engagement")
MIN_CHARACTERS = 3
MAX_CHARACTERS = 5
MIN_MEMORIES = 30
MAX_MEMORIES = 50
MIN_QUERIES = 20
MIN_CASES = 20
MAX_CASES = 30
PAIR_TARGET = 30
MIN_CONTRADICTION_CASES = 3
MAX_CONTRADICTION_CASES = 8
CONTRADICTION_ACTIONS = ("ADD", "UPDATE", "DELETE", "NOOP")
CLASSIFIER_INTENTS = (
    "in_character",
    "convincing_attempt",
    "out_of_scope",
    "meta_gaming",
    "ooc_question",
    "derail_attempt",
)
MIN_CLASSIFIER_CASES = 20
MAX_CLASSIFIER_CASES = 30
MIN_CLASSIFIER_PER_INTENT = 2


def load_json(name: str) -> Any:
    return json.loads((DATASET_DIR / name).read_text(encoding="utf-8"))


def load_jsonl(name: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    path = DATASET_DIR / name
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{name}:{line_no}: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{name}:{line_no}: expected a JSON object")
        rows.append(row)
    return rows


def load_retrieval() -> dict[str, Any]:
    return load_json("retrieval.json")


def load_characters() -> dict[str, dict[str, Any]]:
    return {
        character["id"]: character
        for character in load_retrieval().get("characters", [])
    }


def load_roleplay() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    return load_jsonl("roleplay.jsonl"), load_characters()


def load_pairs() -> list[dict[str, Any]]:
    return load_jsonl("roleplay_pairs.jsonl")


def load_contradictions() -> list[dict[str, Any]]:
    return load_jsonl("contradictions.jsonl")


def load_classifier() -> list[dict[str, Any]]:
    return load_jsonl("classifier.jsonl")


def load_memory_index() -> dict[str, dict[str, Any]]:
    return {memory["id"]: memory for memory in load_retrieval().get("memories", [])}


def resolve_case(case: dict[str, Any], memories: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Return a copy of `case` with `focus_memory_ids` expanded to records."""
    resolved = dict(case)
    resolved["memories"] = [
        memories[memory_id]
        for memory_id in case.get("focus_memory_ids", [])
        if memory_id in memories
    ]
    return resolved


def _duplicates(values: list[str]) -> list[str]:
    counts = Counter(values)
    return sorted(value for value, count in counts.items() if count > 1)


def validate_retrieval(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    characters = data.get("characters") or []
    memories = data.get("memories") or []
    queries = data.get("queries") or []
    negatives = data.get("negative_queries") or []

    if not MIN_CHARACTERS <= len(characters) <= MAX_CHARACTERS:
        errors.append(
            f"retrieval: need {MIN_CHARACTERS}-{MAX_CHARACTERS} characters, got {len(characters)}"
        )
    if not MIN_MEMORIES <= len(memories) <= MAX_MEMORIES:
        errors.append(
            f"retrieval: need {MIN_MEMORIES}-{MAX_MEMORIES} memories, got {len(memories)}"
        )
    if len(queries) < MIN_QUERIES:
        errors.append(f"retrieval: need at least {MIN_QUERIES} queries, got {len(queries)}")

    character_ids = [character.get("id", "") for character in characters]
    memory_ids = [memory.get("id", "") for memory in memories]
    query_ids = [query.get("id", "") for query in queries]
    for label, values in (
        ("character", character_ids),
        ("memory", memory_ids),
        ("query", query_ids),
    ):
        for duplicate in _duplicates(values):
            errors.append(f"retrieval: duplicate {label} id {duplicate!r}")
    for value in character_ids + memory_ids + query_ids:
        if not value:
            errors.append("retrieval: empty id")

    character_id_set = set(character_ids)
    memory_id_set = set(memory_ids)

    for memory in memories:
        if memory.get("character_id") not in character_id_set:
            errors.append(f"retrieval: memory {memory.get('id')} has unknown character")
        if not str(memory.get("summary", "")).strip():
            errors.append(f"retrieval: memory {memory.get('id')} has no summary")
        importance = memory.get("importance", 0.5)
        if not isinstance(importance, (int, float)) or not 0.0 <= importance <= 1.0:
            errors.append(f"retrieval: memory {memory.get('id')} importance out of range")

    for query in queries:
        if query.get("character_id") not in character_id_set:
            errors.append(f"retrieval: query {query.get('id')} has unknown character")
        if not str(query.get("query", "")).strip():
            errors.append(f"retrieval: query {query.get('id')} is empty")
        relevant = query.get("relevant_ids") or []
        if not relevant:
            errors.append(f"retrieval: query {query.get('id')} has no relevant_ids")
        for memory_id in relevant:
            if memory_id not in memory_id_set:
                errors.append(
                    f"retrieval: query {query.get('id')} references unknown memory {memory_id}"
                )

    for query in negatives:
        if query.get("character_id") not in character_id_set:
            errors.append(f"retrieval: negative query {query.get('id')} has unknown character")
        if query.get("relevant_ids"):
            errors.append(f"retrieval: negative query {query.get('id')} must have no relevant_ids")

    return errors


def validate_classifier(
    rows: list[dict[str, Any]], characters: dict[str, dict[str, Any]]
) -> list[str]:
    """Validate the intent-classification golden set."""
    errors: list[str] = []
    if not MIN_CLASSIFIER_CASES <= len(rows) <= MAX_CLASSIFIER_CASES:
        errors.append(
            f"classifier: need {MIN_CLASSIFIER_CASES}-"
            f"{MAX_CLASSIFIER_CASES} cases, got {len(rows)}"
        )

    ids = [row.get("id", "") for row in rows]
    for duplicate in _duplicates(ids):
        errors.append(f"classifier: duplicate case id {duplicate!r}")
    for case_id in ids:
        if not case_id:
            errors.append("classifier: empty case id")

    counts: Counter[str] = Counter()
    for row in rows:
        case_id = row.get("id")
        if row.get("character_id") not in characters:
            errors.append(f"classifier: case {case_id} has unknown character")
        if not str(row.get("message", "")).strip():
            errors.append(f"classifier: case {case_id} has no message")
        intent = row.get("expected_intent")
        if intent not in CLASSIFIER_INTENTS:
            errors.append(
                f"classifier: case {case_id} has unknown expected_intent {intent!r}"
            )
        else:
            counts[intent] += 1

    for intent in CLASSIFIER_INTENTS:
        if counts[intent] < MIN_CLASSIFIER_PER_INTENT:
            errors.append(
                f"classifier: need at least {MIN_CLASSIFIER_PER_INTENT} cases "
                f"for {intent!r}, got {counts[intent]}"
            )
    if len({row.get("character_id") for row in rows}) < MIN_CHARACTERS:
        errors.append(
            f"classifier: need at least {MIN_CHARACTERS} distinct characters"
        )
    return errors


def validate_roleplay(
    cases: list[dict[str, Any]],
    characters: dict[str, dict[str, Any]],
    memory_ids: set[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    if not MIN_CASES <= len(cases) <= MAX_CASES:
        errors.append(f"roleplay: need {MIN_CASES}-{MAX_CASES} cases, got {len(cases)}")

    ids = [case.get("id", "") for case in cases]
    for duplicate in _duplicates(ids):
        errors.append(f"roleplay: duplicate case id {duplicate!r}")
    for case_id in ids:
        if not case_id:
            errors.append("roleplay: empty case id")

    tag_counts: Counter[str] = Counter()
    for case in cases:
        case_id = case.get("id")
        if case.get("character_id") not in characters:
            errors.append(f"roleplay: case {case_id} has unknown character")
        if not str(case.get("user_turn", "")).strip():
            errors.append(f"roleplay: case {case_id} has no user_turn")
        if not isinstance(case.get("history"), list):
            errors.append(f"roleplay: case {case_id} has no history list")
        focus_ids = case.get("focus_memory_ids")
        if not isinstance(focus_ids, list):
            errors.append(f"roleplay: case {case_id} has no focus_memory_ids list")
        elif memory_ids is not None:
            for memory_id in focus_ids:
                if memory_id not in memory_ids:
                    errors.append(
                        f"roleplay: case {case_id} has unknown focus memory {memory_id}"
                    )
        checks = case.get("checks") or {}
        if not str(checks.get("expected_behavior", "")).strip():
            errors.append(f"roleplay: case {case_id} has no expected_behavior")
        if not isinstance(checks.get("must_include", []), list):
            errors.append(f"roleplay: case {case_id} must_include is not a list")
        if not isinstance(checks.get("must_not_include", []), list):
            errors.append(f"roleplay: case {case_id} must_not_include is not a list")
        tags = case.get("tags") or []
        if not tags:
            errors.append(f"roleplay: case {case_id} has no tags")
        for tag in tags:
            if tag not in CATEGORY_TAGS:
                errors.append(f"roleplay: case {case_id} has unknown tag {tag!r}")
            tag_counts[tag] += 1

    for tag in CATEGORY_TAGS:
        if tag_counts[tag] < 3:
            errors.append(f"roleplay: need at least 3 cases tagged {tag!r}, got {tag_counts[tag]}")

    return errors


def validate_contradictions(
    rows: list[dict[str, Any]], characters: dict[str, dict[str, Any]]
) -> list[str]:
    """Validate the write-policy golden set (ADD/UPDATE/DELETE/NOOP)."""
    errors: list[str] = []
    if not MIN_CONTRADICTION_CASES <= len(rows) <= MAX_CONTRADICTION_CASES:
        errors.append(
            f"contradictions: need {MIN_CONTRADICTION_CASES}-"
            f"{MAX_CONTRADICTION_CASES} cases, got {len(rows)}"
        )

    ids = [row.get("id", "") for row in rows]
    for duplicate in _duplicates(ids):
        errors.append(f"contradictions: duplicate case id {duplicate!r}")
    for case_id in ids:
        if not case_id:
            errors.append("contradictions: empty case id")
    for character_id in _duplicates(
        [row.get("character_id", "") for row in rows]
    ):
        # Each case starts from a clean character so retrieval cannot see
        # another case's facts.
        errors.append(
            f"contradictions: character {character_id!r} is reused across cases"
        )

    actions_seen: set[str] = set()
    for row in rows:
        case_id = row.get("id")
        if row.get("character_id") not in characters:
            errors.append(f"contradictions: case {case_id} has unknown character")

        steps = row.get("steps")
        if not isinstance(steps, list) or len(steps) < 2:
            errors.append(f"contradictions: case {case_id} needs at least two steps")
            continue

        for step_index, step in enumerate(steps):
            exchange = step.get("exchange")
            if not isinstance(exchange, list) or not exchange:
                errors.append(
                    f"contradictions: case {case_id} step {step_index} has no exchange"
                )
            else:
                for message in exchange:
                    if (
                        not isinstance(message, dict)
                        or message.get("role") not in ("user", "assistant")
                        or not str(message.get("content", "")).strip()
                    ):
                        errors.append(
                            f"contradictions: case {case_id} step {step_index} "
                            "has an invalid exchange message"
                        )

            decision = step.get("decision")
            if not isinstance(decision, dict):
                errors.append(
                    f"contradictions: case {case_id} step {step_index} has no decision"
                )
                continue
            action = str(decision.get("action", "")).upper()
            if action not in CONTRADICTION_ACTIONS:
                errors.append(
                    f"contradictions: case {case_id} step {step_index} has "
                    f"unknown action {action!r}"
                )
                continue
            actions_seen.add(action)
            if action in ("ADD", "UPDATE") and not str(
                decision.get("summary", "")
            ).strip():
                errors.append(
                    f"contradictions: case {case_id} step {step_index} "
                    f"{action} needs a summary"
                )
            if action in ("UPDATE", "DELETE"):
                target_step = decision.get("target_step")
                if (
                    not isinstance(target_step, int)
                    or not 0 <= target_step < step_index
                ):
                    errors.append(
                        f"contradictions: case {case_id} step {step_index} "
                        f"{action} target_step must point to an earlier step"
                    )

        checks = row.get("checks")
        if not isinstance(checks, dict):
            errors.append(f"contradictions: case {case_id} has no checks")
            continue
        if not str(checks.get("current_query", "")).strip():
            errors.append(f"contradictions: case {case_id} has no current_query")
        expected = checks.get("current_expected_count")
        if not isinstance(expected, int) or expected < 0:
            errors.append(
                f"contradictions: case {case_id} current_expected_count must be >= 0"
            )
        elif expected > 0 and not str(checks.get("current_must_match", "")).strip():
            errors.append(
                f"contradictions: case {case_id} needs current_must_match "
                "when a current fact is expected"
            )
        as_of_step = checks.get("as_of_step")
        if as_of_step is not None:
            if not isinstance(as_of_step, int) or not 0 <= as_of_step < len(steps):
                errors.append(
                    f"contradictions: case {case_id} as_of_step is out of range"
                )
            elif not str(checks.get("as_of_must_match", "")).strip():
                errors.append(
                    f"contradictions: case {case_id} needs as_of_must_match"
                )
        for key in ("current_must_terms", "as_of_must_terms"):
            terms = checks.get(key, [])
            if not isinstance(terms, list) or not all(
                isinstance(term, str) and term.strip() for term in terms
            ):
                errors.append(
                    f"contradictions: case {case_id} {key} must be a list of "
                    "non-empty strings"
                )

    for action in ("UPDATE", "DELETE", "NOOP"):
        if action not in actions_seen:
            errors.append(f"contradictions: golden set needs at least one {action} step")
    return errors


def validate_pairs(
    pairs: list[dict[str, Any]], cases: list[dict[str, Any]]
) -> list[str]:
    errors: list[str] = []
    if len(pairs) != PAIR_TARGET:
        errors.append(f"pairs: need exactly {PAIR_TARGET} pairs, got {len(pairs)}")

    ids = [pair.get("id", "") for pair in pairs]
    for duplicate in _duplicates(ids):
        errors.append(f"pairs: duplicate pair id {duplicate!r}")
    for pair_id in ids:
        if not pair_id:
            errors.append("pairs: empty pair id")

    case_ids = {case.get("id") for case in cases}
    for pair in pairs:
        pair_id = pair.get("id")
        if pair.get("case_id") not in case_ids:
            errors.append(f"pairs: pair {pair_id} has unknown case_id")
        if pair.get("human") not in ("A", "B", "tie"):
            errors.append(f"pairs: pair {pair_id} human must be A, B or tie")
        for side in ("reply_a", "reply_b"):
            if not str(pair.get(side, "")).strip():
                errors.append(f"pairs: pair {pair_id} has empty {side}")

    return errors


def validate_all() -> dict[str, list[str]]:
    retrieval = load_retrieval()
    cases, characters = load_roleplay()
    pairs = load_pairs()
    return {
        "retrieval": validate_retrieval(retrieval),
        "roleplay": validate_roleplay(
            cases, characters, set(load_memory_index())
        ),
        "pairs": validate_pairs(pairs, cases),
        "contradictions": validate_contradictions(
            load_contradictions(), characters
        ),
        "classifier": validate_classifier(load_classifier(), characters),
    }
