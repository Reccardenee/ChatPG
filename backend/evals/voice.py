"""Voice/STT eval: word error rate and proper-name recovery (P1-6).

The manifest is JSONL, one clip per line:

    {"id": "clip-001", "audio": "clips/001.wav",
     "reference": "Lysandra met Captain Roderic at the north gate.",
     "names": ["Lysandra", "Captain Roderic", "north gate"],
     "speaker": "spk-01", "condition": "clean"}

`audio` is resolved relative to the manifest's directory.  The runner compares
Whisper with and without the initial prompt, on one or more cached model sizes,
and reports corpus-level WER plus name error rate.  Corpus-level WER is the
total word errors divided by total reference words, not the mean of per-clip
ratios, so long clips do not dominate differently between runs.
"""
from __future__ import annotations

import json
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Optional

from app.config import settings
from app.services.stt import STTService
from app.services.stt_prompt import build_initial_prompt
from evals.gates import checks_markdown, evaluate
from evals.report import (
    REPORT_SCHEMA_VERSION,
    file_sha256,
    markdown_table,
    run_metadata,
    write_report,
)
from evals.wer import missing_names, word_error_rate

DEFAULT_PROMPT_PREFIX = "Names and places: "


class VoiceEvalError(RuntimeError):
    pass


def load_manifest(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise VoiceEvalError(f"voice manifest not found: {path}")
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise VoiceEvalError(f"{path.name}:{number}: invalid JSON: {exc}")
        if not isinstance(row, dict):
            raise VoiceEvalError(f"{path.name}:{number}: expected a JSON object")
        clip_id = str(row.get("id", "")).strip()
        if not clip_id:
            raise VoiceEvalError(f"{path.name}:{number}: missing id")
        if clip_id in seen:
            raise VoiceEvalError(f"{path.name}:{number}: duplicate id {clip_id!r}")
        seen.add(clip_id)
        audio = str(row.get("audio", "")).strip()
        if not audio:
            raise VoiceEvalError(f"{path.name}:{number}: missing audio")
        reference = str(row.get("reference", "")).strip()
        if not reference:
            raise VoiceEvalError(f"{path.name}:{number}: missing reference")
        names = row.get("names") or []
        if not isinstance(names, list):
            raise VoiceEvalError(f"{path.name}:{number}: names must be a list")
        row["id"] = clip_id
        row["audio_path"] = (path.parent / audio).resolve()
        row["names"] = [str(name).strip() for name in names if str(name).strip()]
        rows.append(row)
    if not rows:
        raise VoiceEvalError(f"voice manifest is empty: {path}")
    return rows


def prompt_for(row: dict[str, Any]) -> str:
    explicit = str(row.get("prompt", "")).strip()
    if explicit:
        return explicit
    return build_initial_prompt(
        character_names=row.get("names", []),
        scene_name=row.get("scene", ""),
        terms=row.get("terms", []),
        max_chars=settings.whisper_initial_prompt_max_chars,
        prefix=str(row.get("prompt_prefix") or DEFAULT_PROMPT_PREFIX),
    )


def _readable_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if not row.get("error")]


def _aggregate(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    rows = list(rows)
    readable = _readable_rows(rows)
    words = sum(row["reference_words"] for row in readable)
    errors = sum(row["word_errors"] for row in readable)
    names = sum(row["names_total"] for row in readable)
    names_missing = sum(row["names_missing"] for row in readable)
    latencies = [row["latency_seconds"] for row in readable]
    return {
        "clips": len(rows),
        "readable": len(readable),
        "read_errors": len(rows) - len(readable),
        "vad_rejected": sum(1 for row in readable if not row["vad_passed"]),
        "low_confidence": sum(1 for row in readable if row["low_confidence"]),
        "reference_words": words,
        "word_errors": errors,
        "wer": round(errors / words, 4) if words else None,
        "mean_clip_wer": (
            round(statistics.mean(row["wer"] for row in readable), 4)
            if readable else None
        ),
        "names_total": names,
        "names_missing": names_missing,
        "name_error_rate": round(names_missing / names, 4) if names else None,
        "mean_latency_seconds": (
            round(statistics.mean(latencies), 3) if latencies else None
        ),
        "audio_seconds": round(sum(row["duration_seconds"] for row in readable), 2),
    }


def _group(
    rows: list[dict[str, Any]], keys: tuple[str, ...]
) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[tuple(row[key] for key in keys)].append(row)
    return grouped


def run_voice(
    out_dir: Path,
    manifest_path: Path,
    *,
    model_sizes: Iterable[str] = ("small",),
    compute_type: Optional[str] = None,
    prompt_mode: str = "both",
    limit: int = 0,
) -> tuple[Path, Path]:
    if prompt_mode not in ("off", "on", "both"):
        raise VoiceEvalError(f"unknown prompt mode: {prompt_mode}")
    models = [model.strip() for model in model_sizes if model.strip()]
    if not models:
        raise VoiceEvalError("at least one Whisper model is required")
    rows = load_manifest(manifest_path)
    if limit:
        rows = rows[:limit]
    modes = [False, True] if prompt_mode == "both" else [prompt_mode == "on"]
    prompt_prefixes = sorted({
        str(row.get("prompt_prefix") or DEFAULT_PROMPT_PREFIX)
        for row in rows
        if not str(row.get("prompt", "")).strip()
    })

    results: list[dict[str, Any]] = []
    for model_size in models:
        service = STTService(model_size=model_size, compute_type=compute_type)
        for row in rows:
            prompt = prompt_for(row)
            audio_bytes = b""
            try:
                audio_bytes = Path(row["audio_path"]).read_bytes()
            except OSError as exc:
                results.append({
                    **{
                        key: row.get(key) for key in
                        ("id", "speaker", "condition", "reference", "names")
                    },
                    "model": model_size,
                    "prompt_mode": "off",
                    "initial_prompt": "",
                    "hypothesis": "",
                    "wer": 1.0,
                    "word_errors": len(row["reference"].split()),
                    "reference_words": len(row["reference"].split()),
                    "names_total": len(row["names"]),
                    "names_missing": len(row["names"]),
                    "vad_passed": False,
                    "low_confidence": False,
                    "duration_seconds": 0.0,
                    "speech_seconds": 0.0,
                    "latency_seconds": 0.0,
                    "error": f"{type(exc).__name__}: {exc}",
                })
                continue
            for with_prompt in modes:
                active_prompt = prompt if with_prompt else ""
                started = time.perf_counter()
                try:
                    result = service.transcribe_detailed(
                        audio_bytes, initial_prompt=active_prompt,
                    )
                    error = ""
                except Exception as exc:  # keep the rest of the corpus running
                    error = f"{type(exc).__name__}: {exc}"
                    result = None
                latency = time.perf_counter() - started

                hypothesis = result.text if result is not None else ""
                errors = word_error_rate(row["reference"], hypothesis)
                name_result = missing_names(row["names"], hypothesis)
                results.append({
                    "id": row["id"],
                    "speaker": row.get("speaker", ""),
                    "condition": row.get("condition", ""),
                    "reference": row["reference"],
                    "names": row["names"],
                    "model": model_size,
                    "prompt_mode": "on" if with_prompt else "off",
                    "initial_prompt": active_prompt,
                    "hypothesis": hypothesis,
                    "wer": round(errors.rate, 4),
                    "word_errors": errors.errors,
                    "substitutions": errors.substitutions,
                    "deletions": errors.deletions,
                    "insertions": errors.insertions,
                    "reference_words": errors.total,
                    "names_total": name_result.total,
                    "names_missing": len(name_result.missing),
                    "missing_names": list(name_result.missing),
                    "vad_passed": bool(result.vad_passed) if result else False,
                    "low_confidence": bool(result.low_confidence) if result else False,
                    "duration_seconds": (
                        round(result.duration_seconds, 3) if result else 0.0
                    ),
                    "speech_seconds": (
                        round(result.speech_seconds, 3) if result else 0.0
                    ),
                    "latency_seconds": round(latency, 3),
                    "error": error,
                })

    summary: dict[str, Any] = {}
    for (model, mode), group in _group(results, ("model", "prompt_mode")).items():
        summary.setdefault(model, {})[mode] = _aggregate(group)

    conditions: dict[str, Any] = {}
    for (model, mode, condition), group in _group(
        results, ("model", "prompt_mode", "condition")
    ).items():
        conditions.setdefault(f"{model}/{mode}", {})[condition or "unspecified"] = (
            _aggregate(group)
        )

    manifest_sha = file_sha256(manifest_path)
    run = run_metadata(
        suite="voice",
        dataset=manifest_path.name,
        dataset_sha256=manifest_sha,
        config={
            "models": models,
            "compute_type": compute_type or settings.whisper_compute_type,
            "prompt_mode": prompt_mode,
            "prompt_prefixes": prompt_prefixes,
            "limit": limit,
        },
    )
    stamp = run["generated_at"].replace(":", "").replace("-", "")
    payload = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "run": run,
        "kind": "voice",
        "generated_at": run["generated_at"],
        "git_commit": run["git_commit"],
        "manifest": manifest_path.name,
        "manifest_sha256": manifest_sha,
        "models": models,
        "compute_type": compute_type or settings.whisper_compute_type,
        "prompt_mode": prompt_mode,
        "prompt_prefixes": prompt_prefixes,
        "case_count": len(rows),
        "summary": summary,
        "conditions": conditions,
        "results": results,
    }
    checks = evaluate(payload)
    payload["checks"] = checks

    summary_rows = []
    for model in models:
        for mode, label in (("off", "off"), ("on", "on")):
            stats = summary.get(model, {}).get(mode)
            if stats is None:
                continue
            summary_rows.append([
                model, label, stats["clips"], stats["vad_rejected"],
                stats["wer"] if stats["wer"] is not None else "-",
                stats["name_error_rate"] if stats["name_error_rate"] is not None else "-",
                stats["mean_latency_seconds"] if stats["mean_latency_seconds"] is not None else "-",
                stats["low_confidence"],
            ])

    condition_rows = []
    for combo, by_condition in conditions.items():
        for condition, stats in sorted(by_condition.items()):
            condition_rows.append([
                combo, condition, stats["clips"], stats["wer"],
                stats["name_error_rate"], stats["vad_rejected"],
            ])

    detail_rows = [
        [
            row["id"], row["model"], row["prompt_mode"], row["condition"] or "-",
            "yes" if row["vad_passed"] else "no",
            row["wer"], row["names_missing"],
            row["latency_seconds"],
            (row["hypothesis"] or row["error"] or "(empty)")[:140],
        ]
        for row in results
    ]

    markdown = "\n".join([
        "# Voice / STT eval",
        "",
        f"Generated: {payload['generated_at']}",
        f"Commit: `{payload['git_commit']}`",
        f"Manifest: `{payload['manifest']}` "
        f"(`{payload['manifest_sha256'][:16]}...`)",
        f"Models: {', '.join(models)} — compute `{payload['compute_type']}`",
        f"Prompt mode: `{prompt_mode}`",
        f"Prompt prefixes: {', '.join(f'`{p}`' for p in prompt_prefixes) or 'none'}",
        f"Clips: {len(rows)}",
        "",
        "WER is corpus-level: total word errors / total reference words. "
        "Name error rate is the fraction of labeled names not present in the "
        "hypothesis after lowercasing and punctuation stripping.",
        "",
        "## Summary",
        "",
        markdown_table(
            ["Model", "Prompt", "Clips", "VAD rejected", "WER",
             "Name error rate", "Mean latency (s)", "Low confidence"],
            summary_rows,
        ),
        "",
        "## Regression gate",
        "",
        checks_markdown(checks),
        "",
        "## By condition",
        "",
        markdown_table(
            ["Run", "Condition", "Clips", "WER", "Name error rate", "VAD rejected"],
            condition_rows,
        ),
        "",
        "## Per clip",
        "",
        markdown_table(
            ["Clip", "Model", "Prompt", "Condition", "VAD", "WER",
             "Names missing", "Latency (s)", "Hypothesis"],
            detail_rows,
        ),
    ])
    return write_report(out_dir, f"voice-{stamp}", payload, markdown)
