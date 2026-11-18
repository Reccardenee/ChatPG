"""P1-6 speech recognition metadata, prompt building, and WER helpers."""
import logging

import numpy as np
from fastapi.testclient import TestClient

from app.config import settings
from app.models.character import Character
from app.schemas.character import CharacterCreate
from app.schemas.scene import SceneCreate
from app.services.character import CharacterService
from app.services.message import MessageService
from app.services.scene import SceneService
from app.services.stt import STTResult, STTService, STTSegment, stt_service
from app.services.stt_prompt import (
    build_initial_prompt,
    build_initial_prompt_from_context,
    extract_proper_nouns,
)


class FakeSegment:
    def __init__(
        self, text=" Hello there.", start=0.0, end=1.5,
        avg_logprob=-0.2, no_speech_prob=0.01, compression_ratio=1.1,
    ):
        self.text = text
        self.start = start
        self.end = end
        self.avg_logprob = avg_logprob
        self.no_speech_prob = no_speech_prob
        self.compression_ratio = compression_ratio


class FakeInfo:
    language = "en"
    language_probability = 0.99


class FakeWhisper:
    def __init__(self, segments=None):
        self.segments = segments if segments is not None else [FakeSegment()]
        self.calls = []

    def transcribe(self, data, **kwargs):
        self.calls.append(kwargs)
        return iter(self.segments), FakeInfo()


def fake_service(segments=None, spans=None, duration_seconds=2.0):
    service = STTService(model_size="fake")
    audio = np.zeros(int(16000 * duration_seconds), dtype=np.float32)
    service._decode_audio = lambda audio_bytes: audio
    service._speech_spans = lambda data: (
        [{"start": 0.2, "end": 1.8}] if spans is None else spans
    )
    whisper = FakeWhisper(segments)
    service._load_whisper = lambda: whisper
    return service, whisper


def test_detailed_transcript_carries_segments_and_confidence():
    service, whisper = fake_service([
        FakeSegment(" Lysandra,", 0.0, 0.8),
        FakeSegment(" wait.", 0.8, 1.5, avg_logprob=-0.3),
    ])

    result = service.transcribe_detailed(b"audio")

    assert result.text == "Lysandra, wait."
    assert result.vad_passed is True
    assert result.duration_seconds == 2.0
    assert result.speech_seconds == 1.6
    assert result.model == "fake"
    assert result.language == "en"
    assert len(result.segments) == 2
    assert result.segments[0].to_dict()["start"] == 0.0
    assert result.low_confidence is False
    assert whisper.calls[0]["beam_size"] == 5


def test_initial_prompt_is_forwarded_only_when_non_empty():
    service, whisper = fake_service()
    service.transcribe_detailed(b"audio", initial_prompt="Names: Lysandra.")
    service.transcribe_detailed(b"audio", initial_prompt="")

    assert whisper.calls[0]["initial_prompt"] == "Names: Lysandra."
    assert "initial_prompt" not in whisper.calls[1]


def test_vad_rejection_distinguishes_silence_from_bad_transcript(caplog):
    service, whisper = fake_service(spans=[])

    with caplog.at_level(logging.INFO):
        result = service.transcribe_detailed(b"audio", initial_prompt="Names: A.")

    assert result.text == ""
    assert result.vad_passed is False
    assert result.segments == ()
    assert result.initial_prompt == "Names: A."
    assert whisper.calls == []
    assert "vad_rejected" in caplog.text


def test_short_speech_span_is_rejected_as_silence(monkeypatch):
    monkeypatch.setattr(settings, "vad_min_speech_seconds", 0.5)
    service, _ = fake_service(spans=[{"start": 0.0, "end": 0.2}])

    result = service.transcribe_detailed(b"audio")

    assert result.vad_passed is False


def test_low_confidence_segment_is_flagged_and_logged(caplog):
    service, _ = fake_service([
        FakeSegment(" unlikely.", avg_logprob=-2.5, no_speech_prob=0.8),
    ])

    with caplog.at_level(logging.WARNING):
        result = service.transcribe_detailed(b"audio")

    assert result.low_confidence is True
    assert "low_confidence" in caplog.text


def test_text_only_transcribe_remains_backwards_compatible():
    service, _ = fake_service([FakeSegment(" still works.")])

    assert service.transcribe(b"audio") == "still works."


def test_stt_endpoint_keeps_text_and_returns_metadata(client: TestClient, monkeypatch):
    captured = {}

    def fake_detailed(audio_bytes, initial_prompt=""):
        captured["initial_prompt"] = initial_prompt
        return STTResult(
            text="Lysandra waits.",
            duration_seconds=2.0,
            speech_seconds=1.5,
            vad_passed=True,
            segments=(STTSegment(0.0, 1.5, "Lysandra waits."),),
            model="fake",
        )

    monkeypatch.setattr(stt_service, "transcribe_detailed", fake_detailed)
    response = client.post(
        "/stt",
        files={"file": ("speech.wav", b"audio", "audio/wav")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["text"] == "Lysandra waits."
    assert data["vad_passed"] is True
    assert data["segments"][0]["text"] == "Lysandra waits."
    assert captured["initial_prompt"] == ""


def test_stt_endpoint_builds_prompt_from_character_context(
    client: TestClient, db_session, monkeypatch
):
    character = CharacterService(db_session).create(
        CharacterCreate(name="Lysandra Vaire")
    )
    captured = {}

    def fake_detailed(audio_bytes, initial_prompt=""):
        captured["initial_prompt"] = initial_prompt
        return STTResult(
            text="", duration_seconds=0.0, speech_seconds=0.0, vad_passed=False,
        )

    monkeypatch.setattr(stt_service, "transcribe_detailed", fake_detailed)
    response = client.post(
        "/stt",
        data={"character_id": character.id},
        files={"file": ("speech.wav", b"audio", "audio/wav")},
    )

    assert response.status_code == 200
    assert "Lysandra Vaire" in captured["initial_prompt"]
    assert captured["initial_prompt"].startswith("Roleplay dialogue.")


def test_context_prompt_collects_scene_participants_and_recent_names(db_session):
    owner = CharacterService(db_session).create(CharacterCreate(name="Lysandra"))
    guest = CharacterService(db_session).create(CharacterCreate(name="Brother Aldric"))
    scene = SceneService(db_session).create(SceneCreate(
        character_id=owner.id,
        name="North Gate",
        description="Cold rain at the gate.",
    ))
    SceneService(db_session).add_character_to_scene(scene.id, guest.id)
    MessageService(db_session).add(
        "session-prompt", "user",
        "Ask Captain Roderic about the Chapel of Saint Brenna.",
    )

    prompt = build_initial_prompt_from_context(
        db_session,
        character_id=owner.id,
        scene_id=scene.id,
        session_id="session-prompt",
    )

    assert prompt.startswith("Roleplay dialogue. Names and places: ")
    assert "Lysandra" in prompt
    assert "Brother Aldric" in prompt
    assert "North Gate" in prompt
    assert "Roderic" in prompt
    assert "Brenna" in prompt


def test_prompt_builder_skips_sentence_start_and_deduplicates():
    prompt = build_initial_prompt(
        character_names=["Lysandra", "lysandra"],
        scene_name="North Gate",
        scene_description="Cold rain. Roderic waits.",
        messages=[{"content": "Ask Captain Roderic."}],
        max_chars=120,
    )

    assert prompt.count("Lysandra") == 1
    assert "Cold" not in prompt
    assert "Ask" not in prompt
    assert "Roderic" in prompt
    assert len(prompt) <= 120


def test_prompt_builder_ignores_none_values():
    prompt = build_initial_prompt(
        character_names=["Lysandra", None], scene_name=None, max_chars=120,
    )

    assert "Lysandra" in prompt
    assert "None" not in prompt


def test_extract_proper_nouns_is_bounded():
    text = " ".join(f"Name{chr(65 + index)}" for index in range(30))
    words = extract_proper_nouns(text, limit=5)

    assert len(words) == 5
    # The first token is dropped as a sentence-start capital, not a name.
    assert words == [f"Name{chr(66 + index)}" for index in range(5)]
