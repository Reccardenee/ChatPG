from fastapi.testclient import TestClient

from app.services.tts import TTSService, tts_service


def test_voice_ids_are_validated():
    for bad in ("../../evil", "en_US-lessac-medium/../../x", "en_US-lessac", "", "EN_us-x-medium"):
        try:
            tts_service.validate_voice(bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad!r} should be rejected")
    assert tts_service.validate_voice("en_GB-northern_english_male-medium")


def test_tts_rejects_path_traversal(client: TestClient):
    response = client.post("/tts", json={"text": "hello", "voice": "../../../tmp/pwned"})
    assert response.status_code == 400


def test_tts_requires_text(client: TestClient):
    assert client.post("/tts", json={"text": "  "}).status_code == 400
    assert client.post("/tts", json={"text": "hi", "speed": 9}).status_code == 422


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
