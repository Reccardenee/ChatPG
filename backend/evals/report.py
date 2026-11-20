"""Report writing helpers for offline evals."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

# Reports are consumed by humans and by `--check`, so the metadata block is
# versioned.  Bump this when a field changes meaning, not when a suite adds a
# suite-specific section.
REPORT_SCHEMA_VERSION = 1

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Files that own prompt text for the LLM-backed suites.  Hashing them gives a
# stable "did the prompt change?" fingerprint without storing prompt text in
# every report.  `evals/judge.py` is excluded here because the judge records
# its own prompt hash.
PROMPT_SOURCES = (
    "app/services/inference.py",
    "app/services/classifier.py",
    "app/services/extraction.py",
    "app/services/guardrail_policy.py",
    "app/services/speaker_selector.py",
    "app/services/llm_json.py",
    "app/services/prompt_budget.py",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prompt_fingerprint() -> dict[str, Any]:
    """Hash the prompt-owning sources so reports can be compared across runs.

    This is intentionally a fingerprint of the files, not of one rendered
    prompt: prompts are assembled per character and per case, so a single
    message hash would only describe one turn.  `sources` makes the report
    self-describing when the combined hash changes.
    """
    sources = {
        rel: file_sha256(BACKEND_DIR / rel)
        for rel in PROMPT_SOURCES
        if (BACKEND_DIR / rel).is_file()
    }
    combined = text_sha256(json.dumps(sources, sort_keys=True))
    return {"sha256": combined, "sources": sources, "version": "prompt-sources-v1"}


def run_metadata(
    *,
    suite: str,
    dataset: str,
    dataset_sha256: str,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    prompt_version: Optional[str] = None,
    prompt_sha256: Optional[str] = None,
    config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Build the canonical metadata block included in every eval report.

    `provider`/`model`/`prompt_*` are null for suites that do not call an LLM
    or do not use a prompt (retrieval and voice).  `config` holds suite-specific
    reproducibility fields such as the retrieval mode or Whisper models.
    """
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "suite": suite,
        "generated_at": now_iso(),
        "git_commit": git_commit(),
        "dataset": dataset,
        "dataset_sha256": dataset_sha256,
        "provider": provider,
        "model": model,
        "prompt_version": prompt_version,
        "prompt_sha256": prompt_sha256,
        "config": config or {},
    }


def markdown_table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    def cell(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = [
        "| " + " | ".join(cell(header) for header in headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(cell(value) for value in row) + " |")
    return "\n".join(lines)


def write_report(
    out_dir: Path,
    stem: str,
    payload: dict[str, Any],
    markdown: str,
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    md_path.write_text(markdown.rstrip() + "\n", encoding="utf-8")
    return json_path, md_path


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
