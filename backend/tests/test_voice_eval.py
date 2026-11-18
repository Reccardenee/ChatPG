"""P1-6 WER metrics and the voice manifest runner."""
import json
from pathlib import Path

import pytest

from app.services.stt import STTResult
from evals.voice import VoiceEvalError, load_manifest, run_voice
from evals.wer import missing_names, word_error_rate


def test_wer_is_zero_for_normalized_identical_text():
    result = word_error_rate("Hello, World!", "hello world")

    assert result.rate == 0.0
    assert result.errors == 0
    assert result.total == 2


def test_wer_counts_substitutions_deletions_and_insertions():
    substitution = word_error_rate("the north gate", "the south gate")
    deletion = word_error_rate("the north gate", "the gate")
    insertion = word_error_rate("the north gate", "the old north gate")

    assert (substitution.substitutions, substitution.deletions,
            substitution.insertions, substitution.rate) == (1, 0, 0, pytest.approx(1 / 3))
    assert (deletion.substitutions, deletion.deletions,
            deletion.insertions, deletion.rate) == (0, 1, 0, pytest.approx(1 / 3))
    assert (insertion.substitutions, insertion.deletions,
            insertion.insertions, insertion.rate) == (0, 0, 1, pytest.approx(1 / 3))


def test_wer_handles_hyphens_apostrophes_and_empty_hypothesis():
    assert word_error_rate("well-known don't", "well known dont").rate == 0.0
    result = word_error_rate("two words", "")
    assert result.deletions == 2
    assert result.rate == 1.0


def test_name_error_rate_checks_case_insensitive_multiword_names():
    result = missing_names(
        ["Lysandra", "Captain Roderic", "north gate"],
        "LYSANDRA waited for the captain roderic at the North Gate.",
    )
    missing = missing_names(
        ["Lysandra", "Captain Roderic"],
        "Lysandra waited for the captain.",
    )

    assert result.missing == ()
    assert result.rate == 0.0
    assert missing.missing == ("Captain Roderic",)
    assert missing.rate == 0.5


def test_load_manifest_resolves_audio_and_rejects_duplicates(tmp_path):
    manifest = tmp_path / "manifest.jsonl"
    manifest.write_text(
        json.dumps({
            "id": "a", "audio": "clips/a.wav", "reference": "hello",
            "names": ["Lysandra"],
        }) + "\n",
        encoding="utf-8",
    )

    rows = load_manifest(manifest)

    assert rows[0]["audio_path"] == (tmp_path / "clips" / "a.wav").resolve()
    assert rows[0]["names"] == ["Lysandra"]

    manifest.write_text(
        "\n".join([
            json.dumps({"id": "a", "audio": "a.wav", "reference": "one"}),
            json.dumps({"id": "a", "audio": "b.wav", "reference": "two"}),
        ]),
        encoding="utf-8",
    )
    with pytest.raises(VoiceEvalError, match="duplicate id"):
        load_manifest(manifest)


def test_librispeech_selection_keeps_name_clips_and_spreads_speakers(
    tmp_path, monkeypatch
):
    from evals import librispeech_manifest as libri

    root = tmp_path / "dev-clean"
    for utterance in ("1272-128104-0000", "1462-170145-0000", "9999-000000-0000"):
        speaker, chapter = utterance.split("-")[:2]
        folder = root / speaker / chapter
        folder.mkdir(parents=True)
        (folder / f"{utterance}.flac").write_bytes(b"audio")
    monkeypatch.setattr(libri, "audio_duration", lambda path: 5.0)

    rows = [
        ("1272-128104-0000", "MISTER QUILTER WRITES WITH EQUAL LUCIDITY"),
        ("1462-170145-0000", "ON THE GENERAL PRINCIPLES OF ART"),
        ("9999-000000-0000", "MARY WENT TO LONDON WITH ME"),
    ]
    selected = libri.select_clips(rows, root, clean_count=2, max_per_speaker=1)

    assert [row["speaker"] for row in selected] == ["1272", "9999"]
    assert selected[0]["names"] == ["QUILTER"]
    assert selected[1]["names"] == ["LONDON", "MARY"]


def test_voice_runner_compares_prompt_on_and_off(tmp_path, monkeypatch):
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"not-real-audio")
    manifest = tmp_path / "manifest.jsonl"
    rows = [
        {
            "id": "name-1", "audio": "clip.wav",
            "reference": "Lysandra met Captain Roderic.",
            "names": ["Lysandra", "Captain Roderic"],
            "speaker": "spk-1", "condition": "clean",
        },
        {
            "id": "name-2", "audio": "clip.wav",
            "reference": "Brother Aldric opened the chapel.",
            "names": ["Brother Aldric"],
            "speaker": "spk-2", "condition": "quiet",
        },
    ]
    manifest.write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
    )

    class FakeSTT:
        def __init__(self, model_size=None, compute_type=None):
            self.model_size = model_size

        def transcribe_detailed(self, audio_bytes, initial_prompt=""):
            text = (
                "Lysandra met Captain Roderic. Brother Aldric opened the chapel."
                if initial_prompt
                else "The woman met the captain. The brother opened the chapel."
            )
            return STTResult(
                text=text,
                duration_seconds=3.0,
                speech_seconds=2.5,
                vad_passed=True,
                initial_prompt=initial_prompt,
                model=self.model_size or "",
            )

    monkeypatch.setattr("evals.voice.STTService", FakeSTT)
    json_path, md_path = run_voice(
        tmp_path / "out", manifest, model_sizes=["fake"], prompt_mode="both",
    )

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["kind"] == "voice"
    assert payload["case_count"] == 2
    assert payload["prompt_prefixes"] == ["Names and places: "]
    assert len(payload["results"]) == 4
    off = payload["summary"]["fake"]["off"]
    on = payload["summary"]["fake"]["on"]
    assert off["wer"] > on["wer"]
    assert off["name_error_rate"] == 1.0
    assert on["name_error_rate"] == 0.0
    assert "Voice / STT eval" in md_path.read_text(encoding="utf-8")
