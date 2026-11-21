import io
import logging
import re
import threading
from pathlib import Path
from typing import Iterator, Optional

import httpx
import numpy as np
import soundfile as sf

from app.config import settings

logger = logging.getLogger(__name__)

PIPER_VOICES_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
VOICE_INDEX_URL = f"{PIPER_VOICES_BASE}/voices.json"

# Piper voice ids look like "en_US-lessac-medium".  Anything else is rejected
# before it can be turned into a file path or a download URL.
VOICE_RE = re.compile(r"^[a-z]{2,3}_[A-Z]{2}-[A-Za-z0-9_]+-(x_low|low|medium|high)$")

# Suggested voices that can be downloaded on demand.
DEFAULT_VOICES = [
    "en_US-lessac-medium",
    "en_US-amy-medium",
    "en_GB-alan-medium",
    "en_GB-northern_english_male-medium",
]


class InvalidVoiceError(ValueError):
    pass


class TTSService:
    def __init__(self, model_dir: Optional[Path] = None):
        self._model_dir = (model_dir or settings.voice_model_path).resolve()
        self._model_dir.mkdir(parents=True, exist_ok=True)
        self._models: dict = {}
        self._lock = threading.Lock()
        self._catalog: Optional[list[str]] = None

    def validate_voice(self, voice: str) -> str:
        if not VOICE_RE.match(voice or ""):
            raise InvalidVoiceError(f"Invalid voice id: {voice!r}")
        path = (self._model_dir / f"{voice}.onnx").resolve()
        if not path.is_relative_to(self._model_dir):
            raise InvalidVoiceError(f"Invalid voice id: {voice!r}")
        return voice

    def _model_path(self, voice: str) -> Path:
        return self._model_dir / f"{voice}.onnx"

    def _config_path(self, voice: str) -> Path:
        return self._model_dir / f"{voice}.onnx.json"

    def installed_voices(self) -> list[str]:
        return sorted(
            p.name[: -len(".onnx")]
            for p in self._model_dir.glob("*.onnx")
            if VOICE_RE.match(p.name[: -len(".onnx")]) and self._config_path(p.name[: -len(".onnx")]).exists()
        )

    def catalog(self) -> list[str]:
        """All voices published in the Piper voice index (cached)."""
        if self._catalog is None:
            resp = httpx.get(VOICE_INDEX_URL, follow_redirects=True, timeout=30)
            resp.raise_for_status()
            self._catalog = sorted(k for k in resp.json() if VOICE_RE.match(k))
        return self._catalog

    def list_voices(self, include_catalog: bool = False) -> list[str]:
        voices = set(self.installed_voices()) | set(DEFAULT_VOICES)
        if include_catalog:
            voices |= set(self.catalog())
        return sorted(voices)

    @staticmethod
    def _voice_url_path(voice: str) -> str:
        lang_region, *name_parts, quality = voice.split("-")
        lang = lang_region.split("_")[0]
        return f"{lang}/{lang_region}/{'-'.join(name_parts)}/{quality}/{voice}"

    def _download_voice(self, voice: str) -> None:
        if self._model_path(voice).exists() and self._config_path(voice).exists():
            return
        base = f"{PIPER_VOICES_BASE}/{self._voice_url_path(voice)}"
        logger.info("Downloading Piper voice %s", voice)
        for ext in (".onnx.json", ".onnx"):
            dest = self._model_dir / f"{voice}{ext}"
            tmp = dest.with_suffix(dest.suffix + ".part")
            with httpx.stream("GET", f"{base}{ext}", follow_redirects=True, timeout=120) as resp:
                resp.raise_for_status()
                with tmp.open("wb") as fh:
                    for chunk in resp.iter_bytes():
                        fh.write(chunk)
            tmp.replace(dest)

    def _load(self, voice: str):
        from piper import PiperVoice
        with self._lock:
            if voice not in self._models:
                self._download_voice(voice)
                self._models[voice] = PiperVoice.load(
                    str(self._model_path(voice)),
                    config_path=str(self._config_path(voice)),
                )
            return self._models[voice]

    def synthesize(self, text: str, voice: str = "", speed: float = 1.0) -> bytes:
        voice = self.validate_voice(voice or settings.default_voice_preset or DEFAULT_VOICES[0])
        audio, sample_rate = self._infer(text, voice, speed)
        buf = io.BytesIO()
        sf.write(buf, audio, sample_rate, format="WAV")
        return buf.getvalue()

    def stream(
        self, text: str, voice: str = "", speed: float = 1.0
    ) -> Iterator[tuple[np.ndarray, int]]:
        """Yield audio as Piper produces it, one sentence-sized chunk at a time.

        The first chunk is available before the rest of a multi-sentence reply
        has been synthesized, which is what makes time-to-first-audio shorter
        than the full-blob `/tts` endpoint.
        """
        voice = self.validate_voice(
            voice or settings.default_voice_preset or DEFAULT_VOICES[0]
        )
        model = self._load(voice)
        config = self._synthesis_config(speed)
        for chunk in model.synthesize(text, syn_config=config):
            audio = chunk.audio_float_array
            if len(audio):
                yield audio, chunk.sample_rate

    def _infer(self, text: str, voice: str, speed: float) -> tuple[np.ndarray, int]:
        model = self._load(voice)
        config = self._synthesis_config(speed)
        chunks = list(model.synthesize(text, syn_config=config))
        if not chunks:
            return np.zeros(0, dtype=np.float32), model.config.sample_rate
        audio = np.concatenate([c.audio_float_array for c in chunks])
        return audio, chunks[0].sample_rate

    @staticmethod
    def _synthesis_config(speed: float):
        from piper import SynthesisConfig

        speed = min(4.0, max(0.25, float(speed or 1.0)))
        return SynthesisConfig(length_scale=1.0 / speed)


def float_to_pcm16(audio: np.ndarray) -> bytes:
    """Encode normalized float audio as little-endian signed 16-bit PCM."""
    clipped = np.clip(audio, -1.0, 1.0)
    return (clipped * 32767.0).astype("<i2").tobytes()


tts_service = TTSService()
