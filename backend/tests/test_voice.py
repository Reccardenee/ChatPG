import base64
import json

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.services.tts import InvalidVoiceError, TTSService, float_to_pcm16, tts_service
from app.services.tts_style import InvalidStyleError, parse_segments, resolve_style


def _events(body: str) -> list[tuple[str, dict]]:
    parsed: list[tuple[str, dict]] = []
    for block in body.strip().split("\n\n"):
        event = ""
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = line[5:].strip()
        parsed.append((event, json.loads(data)))
    return parsed


class FakeStreamingTTS:
    def __init__(self, fail: bool = False, invalid: bool = False):
        self.fail = fail
        self.invalid = invalid

    def validate_voice(self, voice: str) -> str:
        if voice == "../bad":
            raise InvalidVoiceError(f"Invalid voice id: {voice!r}")
        return "fake"

    def stream(self, text: str, voice: str = "", speed: float = 1.0, style: str = ""):
        if self.invalid:
            raise InvalidVoiceError(f"Unknown voice id: {voice!r}")
        if self.fail:
            raise RuntimeError("model exploded")
        yield np.full(220, 0.25, dtype=np.float32), 22050
        yield np.zeros(110, dtype=np.float32), 22050


def test_voice_ids_are_validated():
    for bad in ("../../evil", "en_US-lessac-medium/../../x", "en_US-lessac", "", "EN_us-x-medium"):
        try:
            tts_service.validate_voice(bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad!r} should be rejected")
    assert tts_service.validate_voice("en_GB-northern_english_male-medium")


class _FakeDownload:
    def __init__(self, status_code: int):
        request = httpx.Request("GET", "https://example.test/voice")
        self._response = httpx.Response(status_code, request=request)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        self._response.raise_for_status()

    def iter_bytes(self):
        return iter(())


def test_missing_catalog_voice_is_reported_as_invalid(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.services.tts.httpx.stream", lambda *args, **kwargs: _FakeDownload(404)
    )
    service = TTSService(model_dir=tmp_path)

    with pytest.raises(InvalidVoiceError):
        service.synthesize("hello", voice="en_US-lessac-medium")


def test_tts_rejects_path_traversal(client: TestClient):
    response = client.post("/tts", json={"text": "hello", "voice": "../../../tmp/pwned"})
    assert response.status_code == 400


def test_tts_requires_text(client: TestClient):
    assert client.post("/tts", json={"text": "  "}).status_code == 400
    assert client.post("/tts", json={"text": "hi", "speed": 9}).status_code == 422
    assert client.post("/tts", json={"text": "hi", "style": "shouty"}).status_code == 400


def test_list_voices_reports_installed(client: TestClient, tmp_path, monkeypatch):
    (tmp_path / "en_US-lessac-medium.onnx").write_bytes(b"")
    (tmp_path / "en_US-lessac-medium.onnx.json").write_text("{}")
    (tmp_path / "not-a-voice.onnx").write_bytes(b"")
    local = TTSService(model_dir=tmp_path)
    monkeypatch.setattr("app.routers.voice.tts_service", local)

    data = client.get("/voices").json()
    assert data["installed"] == ["en_US-lessac-medium"]
    assert "en_US-lessac-medium" in data["voices"]
    assert "not-a-voice" not in data["voices"]


def test_voice_url_path():
    assert TTSService._voice_url_path("en_GB-northern_english_male-medium") == (
        "en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium"
    )


def test_stt_rejects_empty_and_garbage(client: TestClient):
    assert client.post("/stt", files={"file": ("a.webm", b"", "audio/webm")}).status_code == 400
    assert client.post("/stt", files={"file": ("a.webm", b"not audio", "audio/webm")}).status_code == 400


def test_float_to_pcm16_clips_and_is_little_endian():
    pcm = float_to_pcm16(np.array([0.0, 0.5, -0.5, 2.0], dtype=np.float32))

    values = np.frombuffer(pcm, dtype="<i2").tolist()
    assert values[0] == 0
    assert values[1] == 16383  # 0.5 * 32767
    assert values[2] == -16383
    assert values[3] == 32767  # clipped


def test_style_presets_resolve_with_aliases():
    assert resolve_style("").name == "neutral"
    assert resolve_style("QUIET").name == "soft"
    assert resolve_style("normal").name == "neutral"
    with pytest.raises(InvalidStyleError):
        resolve_style("shouty")


def test_parse_segments_applies_tags_and_strips_unknown_annotations():
    segments = parse_segments(
        "Come closer. [whisper] Not that close. [angry] Leave. [laughs]",
        "calm",
    )

    assert [segment.text for segment in segments] == [
        "Come closer.",
        "Not that close.",
        "Leave.",
    ]
    assert [segment.style.name for segment in segments] == [
        "calm",
        "whisper",
        "angry",
    ]


def test_synthesis_config_combines_character_speed_and_style():
    neutral = TTSService._synthesis_config(1.0)
    angry = TTSService._synthesis_config(1.0, resolve_style("angry"))

    assert neutral.length_scale == pytest.approx(1.0)
    assert angry.length_scale == pytest.approx(1 / 1.08)
    assert angry.volume == pytest.approx(1.2)
    assert angry.noise_scale == pytest.approx(0.85)


class FakeChunk:
    def __init__(self, audio: np.ndarray, sample_rate: int = 22050):
        self.audio_float_array = audio
        self.sample_rate = sample_rate


class FakeModel:
    def __init__(self):
        self.calls: list[tuple[str, object]] = []

    def synthesize(self, text: str, syn_config=None):
        self.calls.append((text, syn_config))
        yield FakeChunk(np.full(10, 0.1, dtype=np.float32))


def test_stream_splits_styled_segments_and_inserts_a_gap(tmp_path, monkeypatch):
    service = TTSService(model_dir=tmp_path)
    model = FakeModel()
    monkeypatch.setattr(service, "_load", lambda voice: model)

    chunks = list(
        service.stream(
            "[whisper] Come closer. [angry] Leave now.",
            voice="en_US-lessac-medium",
        )
    )

    assert [text for text, _ in model.calls] == ["Come closer.", "Leave now."]
    assert model.calls[0][1].volume == pytest.approx(0.55)
    assert model.calls[1][1].volume == pytest.approx(1.2)
    # one chunk for each segment plus one silence gap between them
    assert len(chunks) == 3
    assert chunks[0][0].size == 10
    assert np.all(chunks[1][0] == 0)
    assert chunks[1][0].size == int(22050 * 0.12)
    assert chunks[2][0].size == 10


def test_tts_stream_emits_start_audio_and_done(client: TestClient, monkeypatch):
    monkeypatch.setattr("app.routers.voice.tts_service", FakeStreamingTTS())

    response = client.post("/tts/stream", json={"text": "hello there"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _events(response.text)
    assert [event for event, _ in events] == ["start", "audio", "audio", "done"]
    assert events[0][1]["voice"] == "fake"
    assert events[0][1]["style"] == "neutral"
    assert events[1][1]["sample_rate"] == 22050
    assert events[1][1]["duration_seconds"] == 0.01
    first = base64.b64decode(events[1][1]["pcm"])
    assert len(first) == 220 * 2
    assert np.frombuffer(first, dtype="<i2")[0] == 8191
    assert events[3][1]["chunks"] == 2


def test_tts_stream_rejects_empty_text_and_invalid_voice(client: TestClient, monkeypatch):
    monkeypatch.setattr("app.routers.voice.tts_service", FakeStreamingTTS())

    assert client.post("/tts/stream", json={"text": "  "}).status_code == 400
    assert (
        client.post(
            "/tts/stream", json={"text": "hello", "voice": "../bad"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/tts/stream", json={"text": "hello", "style": "shouty"}
        ).status_code
        == 400
    )


def test_tts_stream_reports_synthesis_failure_as_an_event(client: TestClient, monkeypatch):
    monkeypatch.setattr("app.routers.voice.tts_service", FakeStreamingTTS(fail=True))

    response = client.post("/tts/stream", json={"text": "hello"})

    assert response.status_code == 200
    events = _events(response.text)
    assert events[0][0] == "start"
    assert events[-1] == ("error", {"detail": "Speech synthesis failed"})


def test_tts_stream_reports_an_unknown_voice_as_an_event(client: TestClient, monkeypatch):
    monkeypatch.setattr("app.routers.voice.tts_service", FakeStreamingTTS(invalid=True))

    response = client.post("/tts/stream", json={"text": "hello"})

    assert response.status_code == 200
    events = _events(response.text)
    assert events[0][0] == "start"
    assert events[-1][0] == "error"
    assert "Unknown voice id" in events[-1][1]["detail"]
