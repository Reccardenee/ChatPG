"""Command line interface for the offline evals.

Examples (run from `backend/`):

    python -m evals validate
    python -m evals run retrieval
    python -m evals run roleplay --provider ollama --model qwen2.5:7b
    python -m evals judge --pairs evals/datasets/roleplay_pairs.jsonl
    python -m evals run all --provider ollama --model qwen2.5:7b
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from app.config import settings
from app.services.embeddings import embedding_service
from evals.dataset import (
    DATASET_DIR,
    load_classifier,
    load_contradictions,
    load_pairs,
    load_retrieval,
    load_roleplay,
    validate_all,
)
from evals.embeddings import fake_embed
from evals.voice import VoiceEvalError, run_voice
from evals.voice_latency import run_voice_latency
from evals.runner import (
    EvalError,
    run_classifier,
    run_contradictions,
    run_judge,
    run_retrieval,
    run_roleplay,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / ".research" / "evals"
DEFAULT_DB = DEFAULT_OUT / "evals.db"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m evals",
        description="Offline retrieval, roleplay and judge evals for ChatPG / ARE.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate", help="validate the tracked eval datasets")

    run = sub.add_parser("run", help="run an eval suite")
    run.add_argument(
        "suite",
        choices=["retrieval", "contradictions", "classifier", "roleplay", "voice", "voice-latency", "all"],
    )
    _add_common(run)
    run.add_argument("--no-judge", action="store_true", help="skip rubric scoring")
    run.add_argument(
        "--temperature", type=float, default=0.0,
        help="fixed chat temperature for reproducible generation (default 0.0)",
    )
    run.add_argument(
        "--live", action="store_true",
        help="contradictions: let the provider make write decisions instead of the dataset",
    )
    run.add_argument(
        "--retrieval-mode", choices=("hybrid", "vector"), default="hybrid",
        help="hybrid: FTS5+vector RRF; vector: pre-P1-7 cosine-only ranking",
    )
    run.add_argument(
        "--manifest", type=Path,
        default=ROOT / ".research" / "voice" / "manifest.jsonl",
        help="voice: JSONL clip manifest (audio stays gitignored)",
    )
    run.add_argument(
        "--whisper-models", default=settings.whisper_model_size,
        help="voice: comma-separated faster-whisper model sizes, e.g. small,base",
    )
    run.add_argument(
        "--whisper-compute-type", default=settings.whisper_compute_type,
        help="voice: CTranslate2 compute type (default from settings)",
    )
    run.add_argument(
        "--prompt-mode", choices=("off", "on", "both"), default="both",
        help="voice: compare no initial prompt, initial prompt, or both",
    )
    run.add_argument(
        "--voice", default=settings.default_voice_preset,
        help="voice-latency: installed Piper voice to synthesize with",
    )
    run.add_argument(
        "--repeats", type=int, default=3,
        help="voice-latency: warm repetitions per benchmark line (default 3)",
    )
    run.add_argument(
        "--check", action="store_true",
        help="exit 1 when a tracked regression floor in thresholds.json is missed",
    )

    judge = sub.add_parser("judge", help="pairwise judge calibration")
    judge.add_argument(
        "--pairs", type=Path, default=None,
        help="pair JSONL; defaults to evals/datasets/roleplay_pairs.jsonl",
    )
    judge.add_argument("--a", type=Path, default=None, help="reply JSONL for side A")
    judge.add_argument("--b", type=Path, default=None, help="reply JSONL for side B")
    judge.add_argument("--judge-provider", default=None)
    judge.add_argument("--judge-model", default=None)
    judge.add_argument("--out", type=Path, default=DEFAULT_OUT)
    judge.add_argument("--limit", type=int, default=0)
    judge.add_argument(
        "--check", action="store_true",
        help="exit 1 when a tracked regression floor in thresholds.json is missed",
    )

    return parser


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--provider", default=settings.llm_provider)
    parser.add_argument("--model", default=settings.llm_model)
    parser.add_argument("--judge-provider", default=None)
    parser.add_argument("--judge-model", default=None)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--embedding", choices=("real", "fake"), default="real",
        help="real uses the production embedding model; fake is a no-download smoke test",
    )


def _install_fake_embeddings() -> None:
    embedding_service.embed = fake_embed  # type: ignore[method-assign]
    embedding_service.embed_batch = lambda texts: [fake_embed(text) for text in texts]  # type: ignore[method-assign]


def cmd_validate() -> int:
    results = validate_all()
    retrieval = load_retrieval()
    cases, characters = load_roleplay()
    pairs = load_pairs()
    contradictions = load_contradictions()
    classifier = load_classifier()

    failed = False
    for suite, errors in results.items():
        status = "OK" if not errors else f"FAIL ({len(errors)})"
        print(f"{suite}: {status}")
        for error in errors:
            print(f"  - {error}")
            failed = True

    tags = Counter(tag for case in cases for tag in case.get("tags", []))
    print(
        f"retrieval: {len(retrieval.get('characters', []))} characters, "
        f"{len(retrieval.get('memories', []))} memories, "
        f"{len(retrieval.get('queries', []))} queries, "
        f"{len(retrieval.get('negative_queries', []))} negative"
    )
    print(
        f"roleplay: {len(cases)} cases, {len(characters)} characters, "
        f"tags={dict(sorted(tags.items()))}"
    )
    print(f"pairs: {len(pairs)}")
    print(f"contradictions: {len(contradictions)} cases")
    print(f"classifier: {len(classifier)} cases")
    return 1 if failed else 0


def _check_reports(outputs: list[tuple[Path, Path]], enabled: bool) -> int:
    """Print each report's regression gate and return 1 when one failed."""
    if not enabled:
        return 0
    failed = False
    for json_path, _ in outputs:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        checks = payload.get("checks") or {}
        status = checks.get("status", "missing")
        if status == "failed":
            failed = True
            print(f"{json_path.name}: regression gate FAILED")
            for check in checks.get("checks", []):
                if check.get("passed") is False:
                    print(
                        f"  - {check['name']}: {check['value']} "
                        f"(floor {check['op']} {check['threshold']})"
                    )
        elif status == "skipped":
            reason = checks.get("skipped_reason") or "not applicable"
            print(f"{json_path.name}: gate skipped ({reason})")
        else:
            print(f"{json_path.name}: gate {status}")
    return 1 if failed else 0


async def cmd_run(args: argparse.Namespace) -> int:
    if args.suite == "voice":
        json_path, md_path = run_voice(
            args.out,
            args.manifest,
            model_sizes=args.whisper_models.split(","),
            compute_type=args.whisper_compute_type,
            prompt_mode=args.prompt_mode,
            limit=args.limit,
        )
        print(f"wrote {json_path}")
        print(f"wrote {md_path}")
        return _check_reports([(json_path, md_path)], args.check)

    if args.suite == "voice-latency":
        json_path, md_path = run_voice_latency(
            args.out, voice=args.voice, repeats=args.repeats,
        )
        print(f"wrote {json_path}")
        print(f"wrote {md_path}")
        return 0

    if args.embedding == "fake":
        _install_fake_embeddings()
    settings.memory_hybrid_enabled = args.retrieval_mode == "hybrid"

    judge_provider = args.judge_provider or args.provider
    judge_model = args.judge_model if args.judge_model is not None else args.model
    outputs: list[tuple[Path, Path]] = []

    if args.suite in ("retrieval", "all"):
        outputs.append(run_retrieval(
            args.out, args.db, limit=args.limit, embedding_mode=args.embedding,
            retrieval_mode=args.retrieval_mode,
        ))
    if args.suite in ("contradictions", "all"):
        outputs.append(await run_contradictions(
            args.out,
            args.db,
            embedding_mode=args.embedding,
            live=args.live,
            provider_name=args.provider,
            model=args.model,
            limit=args.limit,
        ))
    if args.suite in ("classifier", "all"):
        outputs.append(await run_classifier(
            args.out,
            provider_name=args.provider,
            model=args.model,
            limit=args.limit,
        ))
    if args.suite in ("roleplay", "all"):
        outputs.append(await run_roleplay(
            args.out,
            args.db,
            provider_name=args.provider,
            model=args.model,
            judge_provider_name=judge_provider,
            judge_model=judge_model,
            judge_enabled=not args.no_judge,
            temperature=args.temperature,
            limit=args.limit,
            embedding_mode=args.embedding,
        ))
    if args.suite == "all" and not args.no_judge:
        outputs.append(await run_judge(
            args.out,
            judge_provider_name=judge_provider,
            judge_model=judge_model,
            limit=args.limit,
        ))

    for json_path, md_path in outputs:
        print(f"wrote {json_path}")
        print(f"wrote {md_path}")
    return _check_reports(outputs, args.check)


async def cmd_judge(args: argparse.Namespace) -> int:
    judge_provider = args.judge_provider or settings.llm_provider
    judge_model = args.judge_model if args.judge_model is not None else settings.llm_model
    json_path, md_path = await run_judge(
        args.out,
        judge_provider_name=judge_provider,
        judge_model=judge_model,
        pairs_path=args.pairs,
        a_path=args.a,
        b_path=args.b,
        limit=args.limit,
    )
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return _check_reports([(json_path, md_path)], args.check)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            return cmd_validate()
        if args.command == "run":
            return asyncio.run(cmd_run(args))
        if args.command == "judge":
            return asyncio.run(cmd_judge(args))
    except EvalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except VoiceEvalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
