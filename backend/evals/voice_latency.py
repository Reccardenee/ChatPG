"""Voice latency benchmark: current full-blob TTS vs streaming first chunk.

This suite does not check quality; it records the numbers that justify the
streaming TTS path.  Runs are written to `.research/evals/` and are not part of
the default pytest job.  The voice model must be installed under
`backend/models/voice/`; no download is attempted beyond what `tts_service`
already does for a configured voice.
"""
from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.tts import tts_service
from evals.report import run_metadata, text_sha256, write_report

# Synthetic roleplay-shaped lines.  Keep them generic: the benchmark measures
# audio duration and model speed, not acting quality.
LATENCY_LINES: dict[str, str] = {
    "short": "Well met, traveler.",
    "medium": (
        "The river gate closes at dusk, and the ferryman waits until "
        "the last bell before taking the crossing."
    ),
    "multi": (
        "The Sunstone is kept in the north tower of the keep. "
        "Only the warden may enter without an escort. "
        "The river gate closes at dusk, and the ferryman waits until "
        "the last bell before taking the crossing."
    ),
    "long": (
        "The council has not met since the harvest, and the old roads are "
        "watched by riders who answer to no banner. If you mean to reach the "
        "north tower before the snow, you will need a guide who knows the "
        "ferry crossings and the farmer tracks between them. The warden will "
        "not open the gate for a stranger, but she may listen to someone who "
        "carries word from the river villages. Choose your companions "
        "carefully: the mountain passes are no place for a loud argument."
    ),
}


def _dataset_sha() -> str:
    return text_sha256(json.dumps(LATENCY_LINES, sort_keys=True))


def _measure_line(voice: str, text: str, repeats: int) -> dict[str, Any]:
    stream_first: list[float] = []
    stream_total: list[float] = []
    blob_total: list[float] = []
    audio_seconds: list[float] = []

    for _ in range(repeats):
        started = time.perf_counter()
        first_at: float | None = None
        samples = 0
        sample_rate = 0
        for audio, chunk_rate in tts_service.stream(text, voice=voice):
            if first_at is None:
                first_at = time.perf_counter() - started
            sample_rate = chunk_rate
            samples += len(audio)
        total = time.perf_counter() - started
        stream_first.append((first_at or total) * 1000)
        stream_total.append(total * 1000)
        audio_seconds.append(samples / sample_rate if sample_rate else 0.0)

        started = time.perf_counter()
        tts_service.synthesize(text, voice=voice)
        blob_total.append((time.perf_counter() - started) * 1000)

    return {
        "chars": len(text),
        "audio_seconds": round(statistics.mean(audio_seconds), 3),
        "stream_first_chunk_ms": round(statistics.mean(stream_first), 1),
        "stream_total_ms": round(statistics.mean(stream_total), 1),
        "blob_total_ms": round(statistics.mean(blob_total), 1),
        "realtime_factor": round(
            statistics.mean(stream_total) / 1000 / statistics.mean(audio_seconds), 3
        )
        if statistics.mean(audio_seconds)
        else 0.0,
    }


def run_voice_latency(
    out_dir: Path,
    *,
    voice: str | None = None,
    repeats: int = 3,
) -> tuple[Path, Path]:
    voice = tts_service.validate_voice(
        voice or settings.default_voice_preset
    )
    repeats = max(1, repeats)

    started = time.perf_counter()
    tts_service._load(voice)  # noqa: SLF001 - the benchmark times the real load
    cold_load_ms = (time.perf_counter() - started) * 1000

    rows = {
        label: _measure_line(voice, text, repeats)
        for label, text in LATENCY_LINES.items()
    }
    summary = {
        "voice": voice,
        "repeats": repeats,
        "cold_load_ms": round(cold_load_ms, 1),
        "stream_first_chunk_ms": round(
            statistics.mean(row["stream_first_chunk_ms"] for row in rows.values()), 1
        ),
        "blob_total_ms": round(
            statistics.mean(row["blob_total_ms"] for row in rows.values()), 1
        ),
    }

    payload = {
        "kind": "voice-latency",
        "run": run_metadata(
            suite="voice-latency",
            dataset="evals.voice_latency.LATENCY_LINES",
            dataset_sha256=_dataset_sha(),
            config={"voice": voice, "repeats": repeats},
        ),
        "summary": summary,
        "lines": rows,
    }

    markdown = _markdown(payload)
    stem = f"voice-latency-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
    return write_report(out_dir, stem, payload, markdown)


def _markdown(payload: dict[str, Any]) -> str:
    summary = payload["summary"]
    lines = [
        "# Voice latency",
        "",
        f"- Voice: `{summary['voice']}`",
        f"- Repeats per line: {summary['repeats']}",
        f"- Cold model load: {summary['cold_load_ms']:.0f} ms",
        f"- Mean first streamed chunk: {summary['stream_first_chunk_ms']:.0f} ms",
        f"- Mean full-blob synthesis: {summary['blob_total_ms']:.0f} ms",
        "",
        "| Line | Chars | Audio (s) | First stream chunk (ms) | Stream total (ms) | Full WAV (ms) | RTF |",
        "|---|---|---|---|---|---|---|",
    ]
    for label, row in payload["lines"].items():
        lines.append(
            f"| {label} | {row['chars']} | {row['audio_seconds']:.2f} | "
            f"{row['stream_first_chunk_ms']:.0f} | {row['stream_total_ms']:.0f} | "
            f"{row['blob_total_ms']:.0f} | {row['realtime_factor']:.2f} |"
        )
    return "\n".join(lines)
