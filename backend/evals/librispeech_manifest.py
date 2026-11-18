"""Build a labeled LibriSpeech dev-clean manifest for the P1-6 voice eval.

LibriSpeech is public read speech, not roleplay.  It is used only as an
external proxy for proper-name recovery because no human roleplay recordings
exist in the repository.  Transcripts are uppercase, so names are selected
from a curated list of common given names, surnames and places.

Usage (from `backend/`, after extracting the corpus):

    python -m evals.librispeech_manifest \
        --root ../.research/voice/librispeech/LibriSpeech/dev-clean \
        --out ../.research/voice/manifest.jsonl

The corpus and generated variants stay under `.research/` (gitignored).
"""
from __future__ import annotations

import argparse
import json
import re
import wave
from collections import defaultdict
from pathlib import Path
from typing import Optional

import numpy as np

from app.services.stt import TARGET_SAMPLE_RATE, STTService

SOURCE = "LibriSpeech dev-clean"
LICENSE = "CC BY 4.0"
PROMPT_PREFIX = "Names and places: "

# Specific people, places and a few literary names.  Generic words that are
# capitalized in every transcript (STREET, RIVER, CHURCH, MISTER, MISSUS,
# nationalities, CHRISTIAN) are deliberately excluded.
NAME_TOKENS = """
ABRAHAM LINCOLN WASHINGTON JEFFERSON ADAMS JACKSON FRANKLIN ROOSEVELT WILSON
HAMILTON GRANT SHERMAN LEE DARWIN NEWTON GALILEO SHAKESPEARE MILTON DANTE HOMER
VIRGIL DICKENS THACKERAY TROLLOPE SCOTT BYRON SHELLEY KEATS WORDSWORTH COLERIDGE
TENNYSON BROWNING CARLYLE RUSKIN MACAULAY GIBBON HUME LOCKE BACON DESCARTES
PLATO ARISTOTLE SOCRATES CAESAR NAPOLEON NELSON WELLINGTON CROMWELL CHARLES
JAMES HENRY GEORGE WILLIAM EDWARD RICHARD ROBERT JOHN THOMAS JOSEPH MICHAEL
PETER PAUL SIMON DAVID DANIEL SAMUEL BENJAMIN ANDREW FRANCIS PATRICK MARGARET
ELIZABETH CATHERINE ANNE JANE MARY MARTHA SARAH SUSAN HELEN EMILY CHARLOTTE
ALICE CLARA FLORENCE EDITH AGNES ELEANOR ISABEL BEATRICE ROSA LOUISA
LONDON PARIS BERLIN VIENNA ROME ATHENS MADRID LISBON DUBLIN EDINBURGH GLASGOW
ENGLAND SCOTLAND IRELAND WALES FRANCE GERMANY ITALY SPAIN RUSSIA PRUSSIA POLAND
EUROPE ASIA AFRICA AMERICA QUILTER SYDNEY NORMAN PRESTY BENNYDECK
""".split()
NAME_SET = set(NAME_TOKENS)
_TOKEN_RE = re.compile(r"[A-Z][A-Z'’-]+")


def read_transcripts(root: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for trans in sorted(root.rglob("*.trans.txt")):
        for line in trans.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            utterance, _, text = line.partition(" ")
            rows.append((utterance, text.strip()))
    return rows


def names_in(text: str) -> list[str]:
    return sorted(set(_TOKEN_RE.findall(text)) & NAME_SET)


def audio_duration(path: Path) -> float:
    return len(STTService._decode_audio(path.read_bytes())) / TARGET_SAMPLE_RATE


def select_clips(
    rows: list[tuple[str, str]],
    root: Path,
    *,
    clean_count: int = 24,
    max_per_speaker: int = 2,
) -> list[dict]:
    by_speaker: dict[str, list[dict]] = defaultdict(list)
    for utterance, text in rows:
        hits = names_in(text)
        if not hits:
            continue
        by_speaker[utterance.split("-")[0]].append({
            "utterance": utterance, "text": text, "names": hits,
        })

    ranked: dict[str, list[dict]] = {}
    for speaker, candidates in by_speaker.items():
        scored = []
        for candidate in candidates:
            path = next(root.rglob(f"{candidate['utterance']}.flac"), None)
            if path is None:
                continue
            duration = audio_duration(path)
            words = len(candidate["text"].split())
            if not (3.0 <= duration <= 15.0) or words > 35 or words < 5:
                continue
            score = (
                len(candidate["names"]),
                -abs(words - 14),
                -abs(duration - 7.0),
            )
            scored.append((score, duration, candidate))
        scored.sort(key=lambda item: item[0], reverse=True)
        ranked[speaker] = [
            {
                **candidate,
                "speaker": speaker,
                "duration": round(duration, 3),
            }
            for _, duration, candidate in scored
        ]

    # First pass: one clip per speaker, so the corpus spans voices.  Later
    # passes add a second clip only when the speaker pool is too small.
    selected: list[dict] = []
    used: dict[str, int] = defaultdict(int)
    for rank in range(max_per_speaker):
        for speaker in sorted(ranked):
            if used[speaker] != rank or rank >= len(ranked[speaker]):
                continue
            if len(selected) >= clean_count:
                return selected
            selected.append(ranked[speaker][rank])
            used[speaker] += 1
    return selected[:clean_count]


def _write_wav(path: Path, audio: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(TARGET_SAMPLE_RATE)
        handle.writeframes(pcm.tobytes())


def _quiet(audio: np.ndarray) -> np.ndarray:
    return (audio * 0.3).astype(np.float32)


def _noisy(audio: np.ndarray, seed: int, snr_db: float = 10.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    speech_rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2))) or 1e-6
    noise_rms = speech_rms / (10 ** (snr_db / 20.0))
    noise = rng.normal(0.0, noise_rms, len(audio)).astype(np.float32)
    return (audio + noise).astype(np.float32)


def build_manifest(
    root: Path,
    out: Path,
    *,
    clean_count: int = 24,
    max_per_speaker: int = 2,
) -> list[dict]:
    rows = read_transcripts(root)
    selected = select_clips(
        rows, root, clean_count=clean_count, max_per_speaker=max_per_speaker
    )
    if not selected:
        raise SystemExit(f"no name-bearing clips found under {root}")

    parsed = dict(rows)
    manifest: list[dict] = []
    variants_dir = out.parent / "derived"
    for index, item in enumerate(selected):
        utterance = item["utterance"]
        source_path = next(root.rglob(f"{utterance}.flac"))
        relative = source_path.relative_to(out.parent).as_posix()
        names = [name.title() for name in item["names"]]
        base = {
            "reference": parsed[utterance],
            "names": names,
            "speaker": item["speaker"],
            "source": SOURCE,
            "license": LICENSE,
            "duration_seconds": item["duration"],
            "prompt_prefix": PROMPT_PREFIX,
        }
        manifest.append({
            "id": f"libri-{utterance}-clean",
            "audio": relative,
            "condition": "clean",
            **base,
        })
        if index < 8:
            audio = STTService._decode_audio(source_path.read_bytes())
            quiet_path = variants_dir / f"libri-{utterance}-quiet.wav"
            _write_wav(quiet_path, _quiet(audio))
            manifest.append({
                "id": f"libri-{utterance}-quiet",
                "audio": quiet_path.relative_to(out.parent).as_posix(),
                "condition": "quiet",
                **base,
            })
            noise_path = variants_dir / f"libri-{utterance}-noise.wav"
            _write_wav(noise_path, _noisy(audio, seed=index + 1))
            manifest.append({
                "id": f"libri-{utterance}-noise",
                "audio": noise_path.relative_to(out.parent).as_posix(),
                "condition": "noisy",
                **base,
            })

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in manifest) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evals.librispeech_manifest",
        description="Build a name-labeled LibriSpeech manifest for the voice eval.",
    )
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--clean-count", type=int, default=24)
    parser.add_argument("--max-per-speaker", type=int, default=2)
    args = parser.parse_args(argv)
    manifest = build_manifest(
        args.root, args.out,
        clean_count=args.clean_count,
        max_per_speaker=args.max_per_speaker,
    )
    print(f"wrote {len(manifest)} clips to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
