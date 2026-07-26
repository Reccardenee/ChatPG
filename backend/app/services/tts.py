import io
import json
import os
import uuid
from pathlib import Path
from typing import Optional

import httpx
import soundfile as sf
import numpy as np

from app.config import settings

VOICE_INDEX_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json"

DEFAULT_VOICES = [
    "en_US-lessac-medium",
    "en_US-amy-medium",
    "en_GB-alan-medium",
    "en_GB-northern_english_male-medium",
]

SAMPLE_RATE = 22050


class TTSService:
    def __init__(self):
        self._model_dir = Path(settings.voice_model_dir)
        self._model_dir.mkdir(parents=True, exist_ok=True)
        self._models: dict[str, "PiperVoice"] = {}

    def _model_path(self, voice: str) -> Path:
        return self._model_dir / f"{voice}.onnx"

    def _config_path(self, voice: str) -> Path:
        return self._model_dir / f"{voice}.onnx.json"

    def list_voices(self) -> list[str]:
        return DEFAULT_VOICES

    def _voice_path(self, voice: str) -> str:
        parts = voice.split("-")
        if len(parts) >= 3:
            lang_region = parts[0]
            lang = lang_region.split("_")[0]
            quality = parts[-1]
            name = "-".join(parts[1:-1])
            return f"{lang}/{lang_region}/{name}/{quality}/{voice}"
        return voice

    def _download_voice(self, voice: str):
        if self._model_path(voice).exists():
            return
        base = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{self._voice_path(voice)}"
        for ext, save_ext in [(".onnx", ".onnx"), (".onnx.json", ".onnx.json")]:
            url = f"{base}{ext}"
            dest = self._model_dir / f"{voice}{save_ext}"
            resp = httpx.get(url, follow_redirects=True, timeout=120)
            resp.raise_for_status()
            dest.write_bytes(resp.content)

    def synthesize(self, text: str, voice: str = "") -> bytes:
        voice = voice or settings.default_voice_preset
        if not voice:
            voice = DEFAULT_VOICES[0]
        self._download_voice(voice)
        audio = self._infer(text, voice)
        buf = io.BytesIO()
        sf.write(buf, audio, SAMPLE_RATE, format="WAV")
        return buf.getvalue()

    def _infer(self, text: str, voice: str) -> np.ndarray:
        from piper import PiperVoice
        if voice not in self._models:
            self._models[voice] = PiperVoice.load(
                str(self._model_path(voice)),
                config_path=str(self._config_path(voice)),
            )
        audio_gen = self._models[voice].synthesize(text)
        audio = np.concatenate([c.audio_float_array for c in audio_gen])
        return audio


tts_service = TTSService()
