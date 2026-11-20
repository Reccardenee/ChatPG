"""Runners for retrieval, roleplay generation, and judge calibration."""
from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.character import Character
from app.models.memory import Memory
from app.providers import get_provider
from app.providers.base import ProviderError
from app.schemas.guardrails import GuardrailsConfig
from app.services.classifier import CLASSIFICATION_PROMPT, INTENTS, intent_classifier
from app.services.embeddings import embedding_service
from app.services.extraction import extraction_service
from app.services.inference import chat_with_character
from app.services.llm_json import stats
from app.services.memory import working_memory
from app.services.vector_memory import (
    POLICY_AMBIGUOUS,
    POLICY_BAD,
    POLICY_DEGRADED,
    POLICY_GOOD,
    assess_retrieval,
    vector_memory,
)
from evals.analysis import text_features
from evals.dataset import (
    DATASET_DIR,
    load_classifier,
    load_contradictions,
    load_memory_index,
    load_pairs,
    load_retrieval,
    load_roleplay,
    resolve_case,
    validate_classifier,
    validate_contradictions,
    validate_pairs,
    validate_retrieval,
    validate_roleplay,
)
from evals.gates import checks_markdown, evaluate
from evals.judge import Judge
from evals.metrics import mean, ndcg_at_k, recall_at_k, reciprocal_rank
from evals.providers import (
    FixedTemperatureProvider,
    RecordingProvider,
    ScriptedJSONProvider,
)
from evals.report import (
    REPORT_SCHEMA_VERSION,
    file_sha256,
    markdown_table,
    prompt_fingerprint,
    run_metadata,
    text_sha256,
    write_jsonl,
    write_report,
)
from evals.store import open_store, seed_characters, seed_from_payload


class EvalError(RuntimeError):
    pass


def _check(errors: list[str]) -> None:
    if errors:
        raise EvalError("\n".join(errors))


def _policy_counts(rows: list[dict]) -> dict[str, int]:
    counts = {
        POLICY_GOOD: 0,
        POLICY_AMBIGUOUS: 0,
        POLICY_BAD: 0,
        POLICY_DEGRADED: 0,
    }
    for row in rows:
        counts[row["policy"]] += 1
    return counts


def _signal_fields(match: Any) -> dict[str, Any]:
    """Top-1 retrieval signals, kept flat so reports diff cleanly."""
    return {
        "vector_score": round(match.vector_score, 6),
        "lexical_score": round(match.lexical_score, 6),
        "rrf": round(match.rrf, 6),
        "vector_rank": match.vector_rank,
        "lexical_rank": match.lexical_rank,
    }


def _text_matches(
    text: str,
    checks: dict[str, Any],
    exact_key: str,
    terms_key: str,
    *,
    live: bool,
) -> bool:
    """Check a fact phrase, or required terms for paraphrased live output."""
    terms = checks.get(terms_key) or []
    if live and terms:
        lowered = text.lower()
        return all(str(term).lower() in lowered for term in terms)
    exact = str(checks.get(exact_key, "")).strip()
    return not exact or exact.lower() in text.lower()


def _character(db: Session, character_id: str) -> Character:
    character = db.query(Character).filter(Character.id == character_id).first()
    if character is None:
        raise EvalError(f"character {character_id!r} was not seeded")
    return character


EVAL_WORLD = "a fantasy city and the wild lands around it"


def _eval_character(raw: dict[str, Any]) -> Character:
    """Build an unsaved Character from a retrieval fixture.

    Retrieval fixtures describe scope as `knows` / `does_not_know`; the
    classifier reads the production `world_type` / `knowledge_focus` shape, so
    map one to the other instead of changing the app's prompt contract.
    """
    scope = raw.get("scope") or {}
    eval_scope = dict(scope)
    eval_scope.setdefault("world_type", EVAL_WORLD)
    if not eval_scope.get("knowledge_focus"):
        eval_scope["knowledge_focus"] = scope.get("knows", [])
    return Character(
        id=raw["id"],
        name=raw["name"],
        race=raw.get("race", ""),
        character_class=raw.get("character_class", ""),
        alignment=raw.get("alignment", ""),
        personality=raw.get("personality") or {},
        scope=eval_scope,
    )


def _classifier_guardrails(raw: dict[str, Any]) -> Optional[GuardrailsConfig]:
    unknown = (raw.get("scope") or {}).get("does_not_know") or []
    if not unknown:
        return None
    return GuardrailsConfig(
        custom_scope_rules=[
            "Does not know: " + ", ".join(str(item) for item in unknown)
        ]
    )


def _json_call_stats(task: str, provider_name: str) -> dict[str, int]:
    counter = stats.snapshot().get(task, {}).get(provider_name, {})
    return {
        key: int(counter.get(key, 0))
        for key in ("calls", "retries", "failures")
    }


def run_retrieval(
    out_dir: Path,
    db_path: Path,
    limit: int = 0,
    embedding_mode: str = "real",
    retrieval_mode: str = "hybrid",
) -> tuple[Path, Path]:
    data = load_retrieval()
    _check(validate_retrieval(data))
    characters = data["characters"]
    memories = data["memories"]
    queries = data["queries"][:limit] if limit else data["queries"]
    negatives = data.get("negative_queries", [])
    character_names = {character["id"]: character["name"] for character in characters}

    previous_hybrid = settings.memory_hybrid_enabled
    settings.memory_hybrid_enabled = retrieval_mode == "hybrid"
    engine, SessionLocal = open_store(db_path)
    try:
        with SessionLocal() as db:
            embedded = seed_from_payload(db, characters, memories)
            query_rows = []
            for query in queries:
                detailed = vector_memory.get_relevant_detailed(
                    character_id=query["character_id"],
                    query=query["query"],
                    limit=settings.memory_top_k,
                    db=db,
                )
                scored = sorted(
                    ((match.entry, match.score) for match in detailed),
                    key=lambda pair: pair[1],
                    reverse=True,
                )
                assessment = assess_retrieval(
                    scored,
                    settings.memory_relevance_threshold,
                    settings.memory_good_margin,
                )
                retrieved = [match.entry.id for match in detailed]
                relevant = query["relevant_ids"]
                query_rows.append({
                    "id": query["id"],
                    "character_id": query["character_id"],
                    "character": character_names.get(query["character_id"], ""),
                    "query": query["query"],
                    "relevant_ids": relevant,
                    "retrieved_ids": retrieved,
                    "top1_id": retrieved[0] if retrieved else None,
                    "top1_summary": detailed[0].entry.summary if detailed else "",
                    "top1_score": round(detailed[0].score, 6) if detailed else None,
                    "top1_signals": _signal_fields(detailed[0]) if detailed else None,
                    "margin": round(assessment.margin, 6),
                    "above_threshold": assessment.count,
                    "policy": assessment.policy,
                    "recall@5": recall_at_k(retrieved, relevant, 5),
                    "mrr": reciprocal_rank(retrieved, relevant),
                    "ndcg@5": ndcg_at_k(retrieved, relevant, 5),
                })

            negative_rows = []
            for query in negatives:
                detailed = vector_memory.get_relevant_detailed(
                    character_id=query["character_id"],
                    query=query["query"],
                    limit=settings.memory_top_k,
                    db=db,
                )
                scored = sorted(
                    ((match.entry, match.score) for match in detailed),
                    key=lambda pair: pair[1],
                    reverse=True,
                )
                assessment = assess_retrieval(
                    scored,
                    settings.memory_relevance_threshold,
                    settings.memory_good_margin,
                )
                negative_rows.append({
                    "id": query["id"],
                    "character_id": query["character_id"],
                    "character": character_names.get(query["character_id"], ""),
                    "query": query["query"],
                    "top1_id": detailed[0].entry.id if detailed else None,
                    "top1_summary": detailed[0].entry.summary if detailed else "",
                    "top1_score": round(detailed[0].score, 6) if detailed else None,
                    "top1_signals": _signal_fields(detailed[0]) if detailed else None,
                    "margin": round(assessment.margin, 6),
                    "above_threshold": assessment.count,
                    "policy": assessment.policy,
                })
    finally:
        settings.memory_hybrid_enabled = previous_hybrid
        engine.dispose()

    metrics = {
        "recall@5": mean(row["recall@5"] for row in query_rows),
        "mrr": mean(row["mrr"] for row in query_rows),
        "ndcg@5": mean(row["ndcg@5"] for row in query_rows),
    }
    dataset_sha = file_sha256(DATASET_DIR / "retrieval.json")
    run = run_metadata(
        suite="retrieval",
        dataset="retrieval.json",
        dataset_sha256=dataset_sha,
        config={
            "embedding_mode": embedding_mode,
            "embedding_model": settings.embedding_model,
            "retrieval_mode": retrieval_mode,
            "limit": limit,
        },
    )
    stamp = run["generated_at"].replace(":", "").replace("-", "")
    payload = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "run": run,
        "kind": "retrieval",
        "generated_at": run["generated_at"],
        "git_commit": run["git_commit"],
        "dataset": "retrieval.json",
        "dataset_sha256": dataset_sha,
        "embedding_mode": embedding_mode,
        "embedding_model": settings.embedding_model,
        "retrieval_mode": retrieval_mode,
        "hybrid": {
            "enabled": retrieval_mode == "hybrid",
            "rrf_k": settings.memory_rrf_k,
            "vector_weight": settings.memory_vector_weight,
            "lexical_weight": settings.memory_lexical_weight,
            "name_weight": settings.memory_name_weight,
        },
        "embedded_memories": embedded,
        "memory_count": len(memories),
        "character_count": len(characters),
        "query_count": len(query_rows),
        "negative_query_count": len(negative_rows),
        "gate": {
            "top_k": settings.memory_top_k,
            "relevance_threshold": settings.memory_relevance_threshold,
            "good_margin": settings.memory_good_margin,
            "positive_policies": _policy_counts(query_rows),
            "negative_policies": _policy_counts(negative_rows),
        },
        "metrics": metrics,
        "queries": query_rows,
        "negative_queries": negative_rows,
    }
    checks = evaluate(payload)
    payload["checks"] = checks

    warning = ""
    if embedded < len(memories):
        warning = (
            f"\n> **Warning:** only {embedded}/{len(memories)} fixture memories got an "
            "embedding. Retrieval is then ranked mostly by importance; install the "
            "sentence-transformers model or run with `--embedding fake` for a smoke test.\n"
        )
    if embedding_mode == "fake":
        warning += (
            "\n> **Warning:** fake embeddings are a deterministic smoke test; the gate "
            "thresholds are calibrated for the real embedding model.\n"
        )

    rows = [
        [
            row["id"],
            row["character"],
            row["query"],
            (row["top1_summary"] or "")[:48],
            "" if not row["top1_signals"] else f"{row['top1_signals']['vector_score']:.3f}",
            "" if not row["top1_signals"] else f"{row['top1_signals']['lexical_score']:.3f}",
            "" if not row["top1_signals"] else f"{row['top1_signals']['rrf']:.5f}",
            row["policy"],
            f"{row['margin']:.3f}",
            f"{row['recall@5']:.2f}",
            f"{row['mrr']:.2f}",
            f"{row['ndcg@5']:.2f}",
            ", ".join(row["relevant_ids"]),
            ", ".join(row["retrieved_ids"]),
        ]
        for row in query_rows
    ]
    negative_table = markdown_table(
        ["ID", "Character", "Query", "Top 1 memory", "Top 1 score", "Margin", "Above", "Policy"],
        [
            [
                row["id"],
                row["character"],
                row["query"],
                (row["top1_summary"] or "")[:60],
                "" if row["top1_score"] is None else f"{row['top1_score']:.4f}",
                f"{row['margin']:.3f}",
                str(row["above_threshold"]),
                row["policy"],
            ]
            for row in negative_rows
        ],
    ) if negative_rows else "_No negative queries._"
    gate = payload["gate"]
    gate_table = markdown_table(
        ["Set", "Good", "Ambiguous", "Bad", "Degraded"],
        [
            [
                label,
                str(counts[POLICY_GOOD]),
                str(counts[POLICY_AMBIGUOUS]),
                str(counts[POLICY_BAD]),
                str(counts[POLICY_DEGRADED]),
            ]
            for label, counts in (
                ("Positive queries", gate["positive_policies"]),
                ("Negative queries", gate["negative_policies"]),
            )
        ],
    )

    markdown = f"""# Retrieval eval

Generated: {payload['generated_at']}
Commit: `{payload['git_commit'] or 'unknown'}`
Dataset: `retrieval.json` (`{payload['dataset_sha256'][:16]}...`)
Embedding: `{embedding_mode}` — model `{settings.embedding_model}` — embedded memories: {embedded}/{len(memories)}
Retrieval: `{retrieval_mode}` (RRF k={settings.memory_rrf_k}; vector weight {settings.memory_vector_weight}; lexical weight {settings.memory_lexical_weight})
{chr(10) + warning if warning else ''}
## Metrics

{markdown_table(["Metric", "Value"], [
    ["Recall@5", f"{metrics['recall@5']:.3f}"],
    ["MRR", f"{metrics['mrr']:.3f}"],
    ["nDCG@5", f"{metrics['ndcg@5']:.3f}"],
])}

## Regression gate

{checks_markdown(checks)}

## Retrieval gate

Top-k {gate['top_k']}; relevance threshold {gate['relevance_threshold']}; good margin {gate['good_margin']}.

{gate_table}

## Per-query results

{markdown_table(
    ["ID", "Character", "Query", "Top 1", "Vector", "Lexical", "RRF", "Policy", "Margin", "Recall@5", "MRR", "nDCG@5", "Relevant", "Retrieved"],
    rows,
)}

## Negative queries

These have no correct memory. The gate should classify them as `bad`; the top-1
score and margin stay visible for recalibration.

{negative_table}
"""
    json_path, md_path = write_report(out_dir, f"retrieval-{stamp}", payload, markdown)
    return json_path, md_path


async def run_classifier(
    out_dir: Path,
    *,
    provider_name: str,
    model: str = "",
    limit: int = 0,
) -> tuple[Path, Path]:
    """Run the six-way intent classifier against its labeled golden set.

    The acceptance signal is JSON reliability: every call must validate
    against `IntentResult` without exhausting the retry. Accuracy is reported
    but not gated, because a prompt or model change can legitimately move it.
    """
    data = load_retrieval()
    characters = {character["id"]: character for character in data["characters"]}
    cases = load_classifier()
    _check(validate_classifier(cases, characters))
    cases = cases[:limit] if limit else cases

    try:
        inner = get_provider(provider_name, model=model or None)
    except (ValueError, ProviderError) as exc:
        raise EvalError(
            f"could not create classifier provider {provider_name!r}: {exc}"
        ) from exc
    provider = RecordingProvider(FixedTemperatureProvider(inner, 0.0))

    rows: list[dict[str, Any]] = []
    total_calls = total_retries = total_failures = 0
    for case in cases:
        raw_character = characters[case["character_id"]]
        character = _eval_character(raw_character)
        guardrails = _classifier_guardrails(raw_character)

        stats.reset()
        before = len(provider.responses)
        result = await intent_classifier.classify(
            character, case["message"], provider, guardrails
        )
        new_responses = provider.responses[before:]
        if not new_responses:
            raise EvalError(
                f"classifier provider {provider_name!r} failed on case "
                f"{case['id']!r} (no response; check that it is running)"
            )
        calls = _json_call_stats("classifier", provider.name)
        total_calls += calls["calls"]
        total_retries += calls["retries"]
        total_failures += calls["failures"]

        expected = case["expected_intent"]
        rows.append({
            "id": case["id"],
            "character_id": case["character_id"],
            "character": raw_character["name"],
            "message": case["message"],
            "expected_intent": expected,
            "observed_intent": result.intent,
            "confidence": round(result.confidence, 4),
            "explanation": result.explanation,
            "match": result.intent == expected,
            "json": calls,
            "attempts": len(new_responses),
            "raw_response": new_responses[-1],
        })

    correct = sum(1 for row in rows if row["match"])
    accuracy = mean(1.0 if row["match"] else 0.0 for row in rows)
    failure_cases = [
        row["id"] for row in rows if row["json"]["failures"] > 0
    ]
    per_intent: dict[str, dict[str, Any]] = {}
    for intent in INTENTS:
        intent_rows = [row for row in rows if row["expected_intent"] == intent]
        intent_correct = sum(1 for row in intent_rows if row["match"])
        per_intent[intent] = {
            "support": len(intent_rows),
            "correct": intent_correct,
            "accuracy": (
                intent_correct / len(intent_rows) if intent_rows else None
            ),
        }
    confusion = {
        expected: {observed: 0 for observed in INTENTS}
        for expected in INTENTS
    }
    for row in rows:
        confusion[row["expected_intent"]][row["observed_intent"]] += 1

    run = run_metadata(
        suite="classifier",
        dataset="classifier.jsonl",
        dataset_sha256=file_sha256(DATASET_DIR / "classifier.jsonl"),
        provider=provider_name,
        model=provider.model,
        prompt_version="classifier-v1",
        prompt_sha256=text_sha256(CLASSIFICATION_PROMPT),
        config={
            "temperature": 0.0,
            "schema_model": "IntentResult",
            "schema_enabled": settings.llm_json_schema_enabled,
            "retry_budget": settings.llm_json_retries,
            "limit": limit,
        },
    )
    stamp = run["generated_at"].replace(":", "").replace("-", "")
    payload = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "run": run,
        "kind": "classifier",
        "generated_at": run["generated_at"],
        "git_commit": run["git_commit"],
        "dataset": "classifier.jsonl",
        "dataset_sha256": run["dataset_sha256"],
        "provider": provider_name,
        "model": provider.model,
        "temperature": 0.0,
        "schema": {
            "model": "IntentResult",
            "enabled": settings.llm_json_schema_enabled,
            "retry_budget": settings.llm_json_retries,
        },
        "case_count": len(rows),
        "metrics": {
            "accuracy": accuracy,
            "correct": correct,
            "json_calls": total_calls,
            "json_retries": total_retries,
            "json_final_failures": total_failures,
            "cases_with_final_failure": len(failure_cases),
            "failure_cases": failure_cases,
            "retry_rate": total_retries / total_calls if total_calls else 0.0,
        },
        "per_intent": per_intent,
        "confusion": confusion,
        "cases": rows,
    }
    checks = evaluate(payload)
    payload["checks"] = checks

    warning = ""
    if not settings.llm_json_schema_enabled:
        warning += (
            "\n> **Warning:** `LLM_JSON_SCHEMA_ENABLED=false`; this run used "
            "`json_object` plus the retry, not native structured output.\n"
        )
    if total_failures:
        warning += (
            f"\n> **Warning:** {total_failures} call(s) exhausted the JSON retry. "
            "The raw responses are in the JSON report.\n"
        )

    per_intent_rows = [
        [
            intent,
            summary["support"],
            summary["correct"],
            "n/a" if summary["accuracy"] is None else f"{summary['accuracy']:.3f}",
        ]
        for intent, summary in per_intent.items()
    ]
    confusion_rows = [
        [
            expected,
            *[str(confusion[expected][observed]) for observed in INTENTS],
        ]
        for expected in INTENTS
    ]
    case_rows = [
        [
            row["id"],
            row["character"],
            row["expected_intent"],
            row["observed_intent"],
            f"{row['confidence']:.2f}",
            "yes" if row["match"] else "no",
            str(row["json"]["calls"]),
            str(row["json"]["retries"]),
            str(row["json"]["failures"]),
            (row["raw_response"] or "")[:70].replace("\n", " "),
        ]
        for row in rows
    ]
    metrics = payload["metrics"]
    markdown = f"""# Intent classifier eval

Generated: {payload['generated_at']}
Commit: `{payload['git_commit'] or 'unknown'}`
Provider: `{provider_name}` / model `{provider.model}`
Dataset: `classifier.jsonl` (`{payload['dataset_sha256'][:16]}...`)
Schema: `IntentResult` — native JSON Schema {"enabled" if settings.llm_json_schema_enabled else "disabled"} — retry budget {settings.llm_json_retries}
Prompt fingerprint: `{run['prompt_version']}` / `{run['prompt_sha256'][:16]}...`
Cases: {len(rows)}
{chr(10) + warning if warning else ''}
## Summary

{markdown_table(["Metric", "Value"], [
    ["Accuracy", f"{metrics['accuracy']:.3f}"],
    ["Correct", f"{metrics['correct']}/{len(rows)}"],
    ["JSON calls", metrics["json_calls"]],
    ["JSON retries", metrics["json_retries"]],
    ["JSON final failures", metrics["json_final_failures"]],
    ["Cases with a final failure", metrics["cases_with_final_failure"]],
])}

The P1-2 acceptance gate is zero final JSON failures: a reply that cannot be
validated after the retry must be visible, not silently replaced by a default.
Accuracy is a prompt/model diagnostic, not a schema-reliability gate.

## Regression gate

{checks_markdown(checks)}

## Per-intent results

{markdown_table(["Intent", "Support", "Correct", "Accuracy"], per_intent_rows)}

## Confusion matrix

{markdown_table(["Expected \\ Observed", *INTENTS], confusion_rows)}

## Per-case results

{markdown_table(
    ["Case", "Character", "Expected", "Observed", "Conf.", "Match", "Calls", "Retries", "Failures", "Raw"],
    case_rows,
)}
"""
    json_path, md_path = write_report(out_dir, f"classifier-{stamp}", payload, markdown)
    return json_path, md_path


async def run_contradictions(
    out_dir: Path,
    db_path: Path,
    embedding_mode: str = "real",
    *,
    live: bool = False,
    provider_name: str = "",
    model: str = "",
    limit: int = 0,
) -> tuple[Path, Path]:
    """Exercise ADD / UPDATE / DELETE / NOOP and validity reads.

    In the default scripted mode the dataset records the decision a correct
    extractor should make. With `live=True`, a real generation provider makes
    the decisions, so the run measures actual write quality rather than only
    the validity machinery.
    """
    cases = load_contradictions()
    retrieval = load_retrieval()
    characters = {character["id"]: character for character in retrieval["characters"]}
    _check(validate_contradictions(cases, characters))
    cases = cases[:limit] if limit else cases

    live_provider: Optional[RecordingProvider] = None
    if live:
        try:
            inner = get_provider(provider_name, model=model or None)
        except (ValueError, ProviderError) as exc:
            raise EvalError(
                f"could not create extraction provider {provider_name!r}: {exc}"
            ) from exc
        live_provider = RecordingProvider(FixedTemperatureProvider(inner, 0.0))

    engine, SessionLocal = open_store(db_path)
    try:
        with SessionLocal() as db:
            seed_characters(db, retrieval["characters"])
            rows = []
            for case in cases:
                case_id = case["id"]
                character = db.query(Character).filter(
                    Character.id == case["character_id"]
                ).first()
                if character is None:
                    raise EvalError(f"contradictions: character {case['character_id']} missing")
                session_id = f"{case_id}:session"
                result_ids: dict[int, str] = {}
                step_rows = []

                for step_index, step in enumerate(case["steps"]):
                    expected_action = str(step["decision"].get("action", "ADD")).upper()
                    source_id = f"{case_id}:{step_index}"
                    observed_actions: list[str] = []

                    if live_provider is not None:
                        provider = live_provider
                        await extraction_service.extract(
                            character,
                            step["exchange"],
                            provider,
                            db,
                            session_id=session_id,
                            source_message_id=source_id,
                        )
                        observed_actions = [
                            decision.action
                            for decision in extraction_service._parse_response(
                                provider.last_response
                            )
                        ]
                        raw_response = provider.last_response
                    else:
                        decision = dict(step["decision"])
                        if "target_step" in decision:
                            target_step = decision.pop("target_step")
                            target_id = result_ids.get(target_step)
                            if not target_id:
                                raise EvalError(
                                    f"contradictions: {case_id} step {step_index} "
                                    f"targets an unresolved step {target_step}"
                                )
                            decision["target_id"] = target_id
                        provider = ScriptedJSONProvider({"memories": [decision]})
                        await extraction_service.extract(
                            character,
                            step["exchange"],
                            provider,
                            db,
                            session_id=session_id,
                            source_message_id=source_id,
                        )
                        observed_actions = [expected_action]
                        raw_response = ""

                    created = db.query(Memory).filter(
                        Memory.character_id == character.id,
                        Memory.session_id == session_id,
                        Memory.source_message_id == source_id,
                        Memory.valid_to.is_(None),
                    ).order_by(Memory.created_at.asc()).all()
                    result_ids[step_index] = created[0].id if created else ""

                    if expected_action == "NOOP":
                        action_match = all(
                            observed == "NOOP" for observed in observed_actions
                        )
                    else:
                        action_match = expected_action in observed_actions

                    step_rows.append({
                        "step": step_index,
                        "expected_action": expected_action,
                        "observed_actions": observed_actions,
                        "action_match": action_match,
                        "created_id": result_ids.get(step_index, ""),
                        "response": raw_response,
                    })

                all_rows = db.query(Memory).filter(
                    Memory.character_id == character.id,
                    Memory.session_id == session_id,
                ).order_by(Memory.created_at.asc()).all()
                current_rows = [row for row in all_rows if row.valid_to is None]
                superseded_rows = [row for row in all_rows if row.valid_to is not None]

                checks = case["checks"]
                # Validity is the subject here: check the current row against
                # the raw ranking. The prompt gate is reported as a diagnostic,
                # not used for pass/fail, because its threshold is calibrated
                # for the real embedding model.
                ranked = vector_memory.get_relevant_scored(
                    character_id=character.id,
                    query=checks["current_query"],
                    limit=settings.memory_top_k,
                    db=db,
                )
                kept_text = " ".join(entry.summary for entry, _ in ranked)
                _, assessment = vector_memory.retrieve_for_prompt(
                    character_id=character.id,
                    query=checks["current_query"],
                    session_id=session_id,
                    top_k=settings.memory_top_k,
                    threshold=settings.memory_relevance_threshold,
                    good_margin=settings.memory_good_margin,
                    db=db,
                )
                current_count_ok = (
                    len(current_rows) == checks["current_expected_count"]
                )
                expected_superseded = checks.get("superseded_expected_count")
                if expected_superseded is None:
                    expected_superseded = sum(
                        1 for step in case["steps"]
                        if str(step["decision"].get("action", "ADD")).upper()
                        in ("UPDATE", "DELETE")
                    )
                superseded_count_ok = len(superseded_rows) == expected_superseded
                current_fact_ok = _text_matches(
                    kept_text,
                    checks,
                    "current_must_match",
                    "current_must_terms",
                    live=live,
                )
                current_ok = current_count_ok and current_fact_ok
                superseded_hidden = True
                if checks.get("superseded_must_not_match"):
                    superseded_hidden = (
                        checks["superseded_must_not_match"].lower() not in kept_text.lower()
                    )

                superseded_at = None
                if checks.get("as_of_step") is not None and superseded_rows:
                    match_text = (
                        checks.get("superseded_must_not_match")
                        or checks.get("as_of_must_match", "")
                    )
                    matching = [
                        row for row in superseded_rows
                        if match_text and match_text.lower() in row.summary.lower()
                    ]
                    candidates = matching or superseded_rows
                    moments = [
                        row.valid_to for row in candidates if row.valid_to is not None
                    ]
                    superseded_at = max(moments) if moments else None

                as_of_ok = None
                as_of_summaries: list[str] = []
                if checks.get("as_of_step") is not None:
                    if superseded_at is None:
                        as_of_ok = False
                    else:
                        as_of = superseded_at - timedelta(microseconds=1)
                        historical = vector_memory.get_relevant_scored(
                            character_id=character.id,
                            query=checks["current_query"],
                            limit=settings.memory_top_k,
                            db=db,
                            as_of=as_of,
                        )
                        as_of_summaries = [entry.summary for entry, _ in historical]
                        as_of_ok = _text_matches(
                            " ".join(as_of_summaries),
                            checks,
                            "as_of_must_match",
                            "as_of_must_terms",
                            live=live,
                        )

                # Structural state: correct row counts and historical
                # visibility. In live mode this separates "the write policy
                # behaved" from "the model wrote a useful summary".
                as_of_state_ok = True
                if (
                    checks.get("as_of_step") is not None
                    and expected_superseded
                ):
                    as_of_state_ok = bool(as_of_summaries)
                state_ok = (
                    current_count_ok and superseded_count_ok and as_of_state_ok
                )
                fact_ok = (
                    current_fact_ok
                    and superseded_hidden
                    and (as_of_ok is not False)
                )
                passed = (
                    (state_ok and fact_ok) if live
                    else (current_ok and superseded_hidden and (as_of_ok is not False))
                )
                rows.append({
                    "id": case_id,
                    "character": character.name,
                    "steps": step_rows,
                    "expected_actions": [
                        step["expected_action"] for step in step_rows
                    ],
                    "observed_actions": [
                        step["observed_actions"] for step in step_rows
                    ],
                    "action_match": all(
                        step["action_match"] for step in step_rows
                    ),
                    "current_rows": [
                        {"id": row.id, "summary": row.summary} for row in current_rows
                    ],
                    "superseded_rows": [
                        {
                            "id": row.id,
                            "summary": row.summary,
                            "superseded_by": row.superseded_by,
                        }
                        for row in superseded_rows
                    ],
                    "current_query": checks["current_query"],
                    "current_policy": assessment.policy,
                    "current_ranked": [entry.summary for entry, _ in ranked],
                    "current_count_ok": current_count_ok,
                    "current_fact_ok": current_fact_ok,
                    "current_ok": current_ok,
                    "superseded_count_ok": superseded_count_ok,
                    "expected_superseded_count": expected_superseded,
                    "state_ok": state_ok,
                    "fact_ok": fact_ok,
                    "superseded_hidden": superseded_hidden,
                    "as_of_ok": as_of_ok,
                    "as_of_summaries": as_of_summaries,
                    "passed": passed,
                })
    finally:
        engine.dispose()

    passed = sum(1 for row in rows if row["passed"])
    dataset_sha = file_sha256(DATASET_DIR / "contradictions.jsonl")
    fingerprint = prompt_fingerprint() if live else None
    run = run_metadata(
        suite="contradictions",
        dataset="contradictions.jsonl",
        dataset_sha256=dataset_sha,
        provider=provider_name if live else None,
        model=model if live else None,
        prompt_version=fingerprint["version"] if fingerprint else None,
        prompt_sha256=fingerprint["sha256"] if fingerprint else None,
        config={
            "mode": "live" if live else "scripted",
            "embedding_mode": embedding_mode,
            "embedding_model": settings.embedding_model,
            "limit": limit,
        },
    )
    stamp = run["generated_at"].replace(":", "").replace("-", "")
    payload = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "run": run,
        "suite": "contradictions",
        "generated_at": run["generated_at"],
        "git_commit": run["git_commit"],
        "dataset_sha256": dataset_sha,
        "mode": "live" if live else "scripted",
        "provider": provider_name if live else None,
        "model": model if live else None,
        "embedding_mode": embedding_mode,
        "embedding_model": settings.embedding_model,
        "gate": {
            "top_k": settings.memory_top_k,
            "relevance_threshold": settings.memory_relevance_threshold,
            "good_margin": settings.memory_good_margin,
        },
        "case_count": len(rows),
        "passed": passed,
        "cases": rows,
    }
    checks = evaluate(payload)
    payload["checks"] = checks

    warning = ""
    if embedding_mode == "fake":
        warning += (
            "\n> **Warning:** fake embeddings are a deterministic smoke test; "
            "the retrieval-gate policy column is not calibrated for them. The "
            "validity checks use the raw ranking, so they remain meaningful.\n"
        )
    if live:
        warning += (
            "\n> **Live extraction:** write decisions come from the generation "
            "model, not the dataset. Action match is diagnostic. **State** checks "
            "row counts and as-of visibility; **Fact** checks that the surviving "
            "summaries answer the query. A case passes only when both do.\n"
        )

    table_rows = [
        [
            row["id"],
            len(row["steps"]),
            " / ".join(
                f"{step['expected_action']}→"
                f"{','.join(step['observed_actions']) or 'none'}"
                for step in row["steps"]
            ),
            len(row["current_rows"]),
            len(row["superseded_rows"]),
            "yes" if row["state_ok"] else "no",
            "yes" if row["fact_ok"] else "no",
            row["current_policy"],
            "yes" if row["passed"] else "no",
        ]
        for row in rows
    ]
    provider_line = (
        f"Provider: `{provider_name}` / model `{model}`\n" if live else ""
    )
    markdown = f"""# Memory write-policy eval

Generated: {payload['generated_at']}
Commit: `{payload['git_commit'] or 'unknown'}`
Mode: `{"live extraction" if live else "scripted decisions"}`
{provider_line}Dataset: `contradictions.jsonl` (`{payload['dataset_sha256'][:16]}...`)
Embedding: `{embedding_mode}` — model `{settings.embedding_model}`
Gate: top-k {payload['gate']['top_k']} — threshold {payload['gate']['relevance_threshold']} — margin {payload['gate']['good_margin']}
Cases: {len(rows)}
{chr(10) + warning if warning else ''}
## Summary

{markdown_table(["Metric", "Value"], [
    ["Cases passed", f"{passed}/{len(rows)}"],
    ["State checks", f"{sum(1 for row in rows if row['state_ok'])}/{len(rows)}"],
    ["Fact checks", f"{sum(1 for row in rows if row['fact_ok'])}/{len(rows)}"],
    ["Current-fact checks", f"{sum(1 for row in rows if row['current_ok'])}/{len(rows)}"],
    ["Superseded rows hidden", f"{sum(1 for row in rows if row['superseded_hidden'])}/{len(rows)}"],
    ["Action match", f"{sum(1 for row in rows if row['action_match'])}/{len(rows)}"],
])}

## Regression gate

{checks_markdown(checks)}

## Per-case results

{markdown_table(
    ["Case", "Steps", "Actions", "Current", "Superseded", "State", "Fact", "Policy", "Pass"],
    table_rows,
)}
"""
    stamp = run["generated_at"].replace(":", "").replace("-", "")
    json_path, md_path = write_report(out_dir, f"contradictions-{stamp}", payload, markdown)
    return json_path, md_path


async def run_roleplay(
    out_dir: Path,
    db_path: Path,
    *,
    provider_name: str,
    model: str = "",
    judge_provider_name: str,
    judge_model: str = "",
    judge_enabled: bool = True,
    temperature: float = 0.0,
    limit: int = 0,
    embedding_mode: str = "real",
) -> tuple[Path, Path]:
    cases, characters = load_roleplay()
    _check(validate_roleplay(cases, characters))
    retrieval = load_retrieval()
    memory_index = load_memory_index()
    cases = cases[:limit] if limit else cases

    try:
        chat_inner = get_provider(provider_name, model=model or None)
    except (ValueError, ProviderError) as exc:
        raise EvalError(f"could not create chat provider {provider_name!r}: {exc}") from exc
    chat_provider = FixedTemperatureProvider(chat_inner, temperature)

    judge: Optional[Judge] = None
    if judge_enabled:
        try:
            judge_inner = get_provider(judge_provider_name, model=judge_model or None)
        except (ValueError, ProviderError) as exc:
            raise EvalError(
                f"could not create judge provider {judge_provider_name!r}: {exc}"
            ) from exc
        judge = Judge(judge_inner)

    engine, SessionLocal = open_store(db_path)
    rows: list[dict[str, Any]] = []
    try:
        with SessionLocal() as db:
            embedded = seed_from_payload(db, retrieval["characters"], retrieval["memories"])
            for case in cases:
                character = _character(db, case["character_id"])
                session_id = f"eval-{case['id']}"
                working_memory.clear(session_id)
                working_memory.create_session(session_id)
                for turn in case.get("history", []):
                    working_memory.add_message(
                        session_id,
                        turn["role"],
                        turn["content"],
                        character_id=character.id if turn["role"] == "assistant" else None,
                    )

                try:
                    result = await chat_with_character(
                        character,
                        session_id,
                        case["user_turn"],
                        db=db,
                        provider=chat_provider,
                    )
                except ProviderError as exc:
                    raise EvalError(
                        f"chat provider failed on case {case['id']!r}: {exc}"
                    ) from exc
                reply = result.message
                features = text_features(reply)

                scored, assessment = vector_memory.retrieve_for_prompt(
                    character_id=character.id,
                    query=case["user_turn"],
                    session_id=session_id,
                    top_k=settings.memory_top_k,
                    threshold=settings.memory_relevance_threshold,
                    good_margin=settings.memory_good_margin,
                    db=db,
                )
                checks = case.get("checks") or {}
                reply_lower = reply.lower()
                include = {
                    term: term.lower() in reply_lower
                    for term in checks.get("must_include", [])
                }
                exclude = {
                    term: term.lower() in reply_lower
                    for term in checks.get("must_not_include", [])
                }
                checks_defined = bool(include or exclude)
                checks_passed = (
                    all(include.values()) and not any(exclude.values())
                    if checks_defined
                    else None
                )

                resolved = resolve_case(case, memory_index)
                judge_case = {
                    **resolved,
                    # Judge what the model could actually see, not only the
                    # golden focus memories; otherwise retrieval failures are
                    # hidden from the rubric.
                    "memories": [
                        {
                            "memory_type": entry.memory_type,
                            "summary": entry.summary,
                            "content": entry.content,
                        }
                        for entry, _ in scored
                    ],
                }
                judge_score = None
                judge_meta: dict[str, Any] = {}
                if judge is not None:
                    judge_score, judge_meta = await judge.score(
                        judge_case, characters[case["character_id"]], reply
                    )

                rows.append({
                    "id": case["id"],
                    "tags": case.get("tags", []),
                    "character_id": case["character_id"],
                    "character": characters[case["character_id"]]["name"],
                    "user_turn": case["user_turn"],
                    "reply": reply,
                    "retrieval": {
                        "policy": assessment.policy,
                        "top1": round(assessment.top1, 6),
                        "margin": round(assessment.margin, 6),
                        "above_threshold": assessment.count,
                        "semantic": assessment.semantic,
                        "kept": len(scored),
                    },
                    "retrieved_memories": [
                        {"id": entry.id, "summary": entry.summary, "score": round(score, 6)}
                        for entry, score in scored
                    ],
                    "checks": {
                        "defined": checks_defined,
                        "must_include": include,
                        "must_not_include": exclude,
                        "passed": checks_passed,
                    },
                    "features": features,
                    "judge": (
                        judge_score.model_dump() if judge_score is not None else None
                    ),
                    "judge_meta": judge_meta,
                })
                working_memory.clear(session_id)
    finally:
        engine.dispose()

    scored_rows = [row for row in rows if row["judge"] is not None]
    rubric_keys = ("consistency", "knowledge", "engagement", "style")
    rubric_means = {
        key: mean(row["judge"][key] for row in scored_rows) for key in rubric_keys
    } if scored_rows else {}
    deterministic_rows = [row for row in rows if row["checks"]["defined"]]
    deterministic_passed = sum(
        1 for row in deterministic_rows if row["checks"]["passed"]
    )
    parse_failures = sum(
        1 for row in rows if judge_enabled and row["judge"] is None
    )

    dataset_sha = file_sha256(DATASET_DIR / "roleplay.jsonl")
    fingerprint = prompt_fingerprint()
    run = run_metadata(
        suite="roleplay",
        dataset="roleplay.jsonl",
        dataset_sha256=dataset_sha,
        provider=provider_name,
        model=chat_inner.model,
        prompt_version=fingerprint["version"],
        prompt_sha256=fingerprint["sha256"],
        config={
            "temperature": temperature,
            "embedding_mode": embedding_mode,
            "judge_provider": judge_provider_name if judge_enabled else None,
            "judge_model": judge_model if judge_enabled else None,
            "limit": limit,
        },
    )
    stamp = run["generated_at"].replace(":", "").replace("-", "")
    stem = f"roleplay-{stamp}"
    replies_path = out_dir / f"{stem}-replies.jsonl"
    write_jsonl(replies_path, rows)

    judge_same = (
        judge_enabled
        and judge_provider_name == provider_name
        and (judge_model or "") == (model or "")
    )
    payload = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "run": run,
        "kind": "roleplay",
        "generated_at": run["generated_at"],
        "git_commit": run["git_commit"],
        "dataset": "roleplay.jsonl",
        "dataset_sha256": dataset_sha,
        "memory_dataset": "retrieval.json",
        "memory_dataset_sha256": file_sha256(DATASET_DIR / "retrieval.json"),
        "provider": provider_name,
        "model": chat_inner.model,
        "temperature": temperature,
        "embedding_mode": embedding_mode,
        "embedded_memories": embedded,
        "prompt": {
            "max_tokens": settings.prompt_max_tokens,
            "memory_max_tokens": settings.memory_max_tokens,
            "memory_position": settings.prompt_memory_position,
            "memory_role": settings.prompt_memory_role,
        },
        "retrieval_gate": {
            "top_k": settings.memory_top_k,
            "relevance_threshold": settings.memory_relevance_threshold,
            "good_margin": settings.memory_good_margin,
            "policies": _policy_counts([row["retrieval"] for row in rows]),
        },
        "case_count": len(rows),
        "deterministic": {
            "passed": deterministic_passed,
            "total": len(deterministic_rows),
            "rate": (
                deterministic_passed / len(deterministic_rows)
                if deterministic_rows
                else None
            ),
        },
        "rubric_means": rubric_means,
        "judge_parse_failures": parse_failures,
        "judge": judge.profile_dict() if judge else None,
        "judge_same_as_chat": judge_same,
        "replies_file": replies_path.name,
        "cases": rows,
    }
    checks = evaluate(payload)
    payload["checks"] = checks

    warning = ""
    if judge_same:
        warning = (
            "\n> **Warning:** the judge uses the same provider and model as the chat "
            "model. Self-enhancement bias is possible; use a different local model for "
            "higher-confidence comparisons.\n"
        )
    if parse_failures:
        warning += (
            f"\n> **Warning:** {parse_failures}/{len(rows)} judge calls did not return "
            "valid rubric JSON. Check the judge model and the raw responses in the JSON report.\n"
        )
    if embedding_mode == "fake":
        warning += (
            "\n> **Warning:** fake embeddings are a deterministic smoke test; retrieval "
            "policies and rubric scores will not match the real embedding model.\n"
        )

    table_rows = []
    for row in rows:
        judge_row = row["judge"] or {}
        table_rows.append([
            row["id"],
            ", ".join(row["tags"]),
            (
                "n/a" if not row["checks"]["defined"]
                else ("yes" if row["checks"]["passed"] else "no")
            ),
            row["retrieval"]["policy"],
            judge_row.get("consistency", "—"),
            judge_row.get("knowledge", "—"),
            judge_row.get("engagement", "—"),
            judge_row.get("style", "—"),
            row["features"]["chars"],
            (row["reply"] or "")[:60].replace("\n", " "),
        ])

    gate = payload["retrieval_gate"]
    summary_rows = [
        [
            "Deterministic checks",
            (
                f"{deterministic_passed}/{len(deterministic_rows)}"
                if deterministic_rows
                else "n/a (no phrase checks)"
            ),
        ],
        [
            "Retrieval policies",
            ", ".join(
                f"{policy} {count}" for policy, count in gate["policies"].items()
            ),
        ],
        *[[f"Rubric: {key}", f"{value:.2f}"] for key, value in rubric_means.items()],
    ]
    if judge_enabled:
        summary_rows.append(["Judge parse failures", parse_failures])
    judge_line = (
        f"`{judge.provider.name}` / model `{judge.model_name}`"
        if judge is not None
        else "disabled"
    )

    markdown = f"""# Roleplay eval

Generated: {payload['generated_at']}
Commit: `{payload['git_commit'] or 'unknown'}`
Provider: `{provider_name}` / model `{chat_inner.model}` / temperature {temperature}
Judge: {judge_line}
Dataset: `roleplay.jsonl` (`{payload['dataset_sha256'][:16]}...`)
Memories: `retrieval.json` (`{payload['memory_dataset_sha256'][:16]}...`)
Embedding: `{embedding_mode}` — embedded memories: {embedded}/{len(retrieval['memories'])}
Prompt: max {settings.prompt_max_tokens} tokens — memory cap {settings.memory_max_tokens} — position `{settings.prompt_memory_position}` / role `{settings.prompt_memory_role}`
Prompt fingerprint: `{run['prompt_version']}` / `{run['prompt_sha256'][:16]}...`
Retrieval gate: top-k {gate['top_k']} — threshold {gate['relevance_threshold']} — good margin {gate['good_margin']}
Cases: {len(rows)}
{chr(10) + warning if warning else ''}
## Summary

{markdown_table(["Metric", "Value"], summary_rows)}

## Regression gate

{checks_markdown(checks)}

## Per-case results

{markdown_table(
    ["Case", "Tags", "Checks", "Policy", "Consist.", "Knowledge", "Engage.", "Style", "Chars", "Reply"],
    table_rows,
)}

Replies are also written to `{replies_path.name}` for offline pairwise judging.
"""
    json_path, md_path = write_report(out_dir, stem, payload, markdown)
    return json_path, md_path


async def run_judge(
    out_dir: Path,
    *,
    judge_provider_name: str,
    judge_model: str = "",
    pairs_path: Optional[Path] = None,
    a_path: Optional[Path] = None,
    b_path: Optional[Path] = None,
    limit: int = 0,
) -> tuple[Path, Path]:
    cases, characters = load_roleplay()
    _check(validate_roleplay(cases, characters))
    memory_index = load_memory_index()
    cases_by_id = {case["id"]: case for case in cases}

    if a_path or b_path:
        if not (a_path and b_path):
            raise EvalError("--a and --b must be provided together")
        a_rows = {row["id"]: row for row in _load_replies(a_path)}
        b_rows = {row["id"]: row for row in _load_replies(b_path)}
        shared = sorted(set(a_rows) & set(b_rows))
        if not shared:
            raise EvalError("--a and --b have no case ids in common")
        pairs = [
            {
                "id": f"compare-{case_id}",
                "case_id": case_id,
                "reply_a": a_rows[case_id]["reply"],
                "reply_b": b_rows[case_id]["reply"],
                "human": None,
            }
            for case_id in shared
        ]
        dataset_name = f"{a_path.name} vs {b_path.name}"
        dataset_hash = hashlib.sha256(
            (file_sha256(a_path) + file_sha256(b_path)).encode("ascii")
        ).hexdigest()
    else:
        pairs = load_pairs()
        if pairs_path is not None:
            pairs = _load_pairs_path(pairs_path)
        _check(validate_pairs(pairs, cases))
        dataset_name = pairs_path.name if pairs_path else "roleplay_pairs.jsonl"
        dataset_hash = file_sha256(pairs_path or (DATASET_DIR / "roleplay_pairs.jsonl"))

    pairs = pairs[:limit] if limit else pairs

    try:
        judge_inner = get_provider(judge_provider_name, model=judge_model or None)
    except (ValueError, ProviderError) as exc:
        raise EvalError(
            f"could not create judge provider {judge_provider_name!r}: {exc}"
        ) from exc
    judge = Judge(judge_inner)

    rows: list[dict[str, Any]] = []
    for pair in pairs:
        case = cases_by_id.get(pair["case_id"])
        if case is None:
            raise EvalError(f"pair {pair['id']!r} references unknown case")
        character = characters[case["character_id"]]
        resolved = resolve_case(case, memory_index)
        try:
            verdict = await judge.compare(
                resolved, character, pair["reply_a"], pair["reply_b"]
            )
        except ProviderError as exc:
            raise EvalError(f"judge provider failed on pair {pair['id']!r}: {exc}") from exc

        human = pair.get("human")
        features_a = text_features(pair["reply_a"])
        features_b = text_features(pair["reply_b"])
        longer = _longer_side(pair["reply_a"], pair["reply_b"])
        rows.append({
            "id": pair["id"],
            "case_id": pair["case_id"],
            "human": human,
            "winner": verdict["winner"],
            "agree": None if human is None or verdict["winner"] is None else verdict["winner"] == human,
            "order_consistent": verdict["order_consistent"],
            "first_winner": verdict["first_winner"],
            "second_winner": verdict["second_winner"],
            "first_rationale": verdict["first_rationale"],
            "second_rationale": verdict["second_rationale"],
            "raw_first": verdict["raw_first"],
            "raw_second": verdict["raw_second"],
            "attempts_first": verdict["attempts_first"],
            "attempts_second": verdict["attempts_second"],
            "features_a": features_a,
            "features_b": features_b,
            "longer": longer,
            "judge_prefers_longer": (
                verdict["winner"] == longer if verdict["winner"] not in (None, "tie") else None
            ),
            "human_prefers_longer": (
                human == longer if human not in (None, "tie") else None
            ),
        })

    labeled = [row for row in rows if row["agree"] is not None]
    non_tie = [row for row in labeled if row["human"] != "tie"]
    metrics = {
        "pair_count": len(rows),
        "order_consistency": mean(1.0 if row["order_consistent"] else 0.0 for row in rows),
        "parse_failure_rate": mean(1.0 if row["winner"] is None else 0.0 for row in rows),
        "agreement": _mean_or_none(1.0 if row["agree"] else 0.0 for row in labeled),
        "agreement_non_tie": _mean_or_none(
            1.0 if row["agree"] else 0.0 for row in non_tie
        ),
        "judge_tie_rate": mean(1.0 if row["winner"] == "tie" else 0.0 for row in rows),
        "human_tie_rate": _mean_or_none(
            1.0 if row["human"] == "tie" else 0.0 for row in labeled
        ),
        "judge_prefers_longer_rate": _mean_or_none(
            1.0 if row["judge_prefers_longer"] else 0.0
            for row in rows if row["judge_prefers_longer"] is not None
        ),
        "human_prefers_longer_rate": _mean_or_none(
            1.0 if row["human_prefers_longer"] else 0.0
            for row in rows if row["human_prefers_longer"] is not None
        ),
    }

    run = run_metadata(
        suite="judge",
        dataset=dataset_name,
        dataset_sha256=dataset_hash,
        provider=judge.provider.name,
        model=judge.model_name,
        prompt_version=judge.prompt_version,
        prompt_sha256=judge.profile.prompt_hash,
        config={"pair_count": len(rows), "limit": limit},
    )
    stamp = run["generated_at"].replace(":", "").replace("-", "")
    payload = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "run": run,
        "kind": "judge",
        "generated_at": run["generated_at"],
        "git_commit": run["git_commit"],
        "dataset": dataset_name,
        "dataset_sha256": dataset_hash,
        "judge": judge.profile_dict(),
        "metrics": metrics,
        "pairs": rows,
    }
    checks = evaluate(payload)
    payload["checks"] = checks
    table_rows = [
        [
            row["id"],
            row["human"] or "—",
            row["winner"] or "parse failure",
            "yes" if row["order_consistent"] else "no",
            "—" if row["agree"] is None else ("yes" if row["agree"] else "no"),
            row["features_a"]["chars"],
            row["features_b"]["chars"],
        ]
        for row in rows
    ]
    markdown = f"""# Judge calibration

Generated: {payload['generated_at']}
Commit: `{payload['git_commit'] or 'unknown'}`
Dataset: `{dataset_name}`
Judge: `{judge.provider.name}` / model `{judge.model_name}` / prompt `{judge.profile.prompt_hash[:16]}...`

## Metrics

{markdown_table(["Metric", "Value"], [
    ["Pairs", metrics["pair_count"]],
    ["Order consistency", _fmt_metric(metrics["order_consistency"])],
    ["Parse failure rate", _fmt_metric(metrics["parse_failure_rate"])],
    ["Agreement with human", _fmt_metric(metrics["agreement"])],
    ["Agreement (non-tie)", _fmt_metric(metrics["agreement_non_tie"])],
    ["Judge tie rate", _fmt_metric(metrics["judge_tie_rate"])],
    ["Human tie rate", _fmt_metric(metrics["human_tie_rate"])],
    ["Judge prefers longer", _fmt_metric(metrics["judge_prefers_longer_rate"])],
    ["Human prefers longer", _fmt_metric(metrics["human_prefers_longer_rate"])],
])}

## Regression gate

{checks_markdown(checks)}

## Per-pair results

{markdown_table(
    ["Pair", "Human", "Judge", "Order consistent", "Agree", "Chars A", "Chars B"],
    table_rows,
)}
"""
    json_path, md_path = write_report(out_dir, f"judge-{stamp}", payload, markdown)
    return json_path, md_path


def _mean_or_none(values) -> Optional[float]:
    values = list(values)
    return mean(values) if values else None


def _fmt_metric(value: Optional[float]) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _longer_side(reply_a: str, reply_b: str) -> str:
    if len(reply_a) == len(reply_b):
        return "tie"
    return "A" if len(reply_a) > len(reply_b) else "B"


def _load_replies(path: Path) -> list[dict[str, Any]]:
    import json

    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if "id" not in row or "reply" not in row:
            raise EvalError(f"{path}:{line_no}: expected id and reply fields")
        rows.append(row)
    return rows


def _load_pairs_path(path: Path) -> list[dict[str, Any]]:
    import json

    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        rows.append(json.loads(line))
    return rows
