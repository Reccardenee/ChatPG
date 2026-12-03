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
from app.services.tts_style import (
    NEUTRAL,
    VoiceStyle,
    parse_segments,
    resolve_style,
)

logger = logging.getLogger(__name__)

# A short beat between differently styled segments.  Piper already pauses
# between sentences, but a tag can split mid-sentence and needs a small gap so
# the change of delivery does not sound clipped.
STYLE_GAP_SECONDS = 0.12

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
                try:
                    resp.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code == 404:
                        raise InvalidVoiceError(f"Unknown voice id: {voice!r}") from exc
                    raise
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

    def synthesize(
        self, text: str, voice: str = "", speed: float = 1.0, style: str = ""
    ) -> bytes:
        voice = self.validate_voice(voice or settings.default_voice_preset or DEFAULT_VOICES[0])
        audio, sample_rate = self._infer(text, voice, speed, style)
        buf = io.BytesIO()
        sf.write(buf, audio, sample_rate, format="WAV")
        return buf.getvalue()

    def stream(
        self, text: str, voice: str = "", speed: float = 1.0, style: str = ""
    ) -> Iterator[tuple[np.ndarray, int]]:
        """Yield audio as Piper produces it, one sentence-sized chunk at a time.

        The first chunk is available before the rest of a multi-sentence reply
        has been synthesized, which is what makes time-to-first-audio shorter
        than the full-blob `/tts` endpoint.  Inline style tags split the text
        into separately configured segments; a short silence is emitted between
        segments that both produce audio.
        """
        voice = self.validate_voice(
            voice or settings.default_voice_preset or DEFAULT_VOICES[0]
        )
        segments = parse_segments(text, style)
        if not segments:
            return
        model = self._load(voice)
        have_audio = False
        for segment in segments:
            config = self._synthesis_config(speed, segment.style)
            segment_started = False
            for chunk in model.synthesize(segment.text, syn_config=config):
                audio = chunk.audio_float_array
                if not len(audio):
                    continue
                if have_audio and not segment_started:
                    yield (
                        np.zeros(
                            int(chunk.sample_rate * STYLE_GAP_SECONDS), dtype=np.float32
                        ),
                        chunk.sample_rate,
                    )
                segment_started = True
                have_audio = True
                yield audio, chunk.sample_rate

    def _infer(
        self, text: str, voice: str, speed: float, style: str = ""
    ) -> tuple[np.ndarray, int]:
        segments = parse_segments(text, style)
        model = self._load(voice)
        sample_rate = model.config.sample_rate
        pieces: list[np.ndarray] = []
        for segment in segments:
            chunks = list(
                model.synthesize(
                    segment.text, syn_config=self._synthesis_config(speed, segment.style)
                )
            )
            audio = [c.audio_float_array for c in chunks if len(c.audio_float_array)]
            if not audio:
                continue
            sample_rate = chunks[0].sample_rate
            if pieces:
                pieces.append(
                    np.zeros(int(sample_rate * STYLE_GAP_SECONDS), dtype=np.float32)
                )
            pieces.extend(audio)
        if not pieces:
            return np.zeros(0, dtype=np.float32), sample_rate
        return np.concatenate(pieces), sample_rate

    @staticmethod
    def _synthesis_config(speed: float, style: VoiceStyle | None = None):
        from piper import SynthesisConfig

        style = style or NEUTRAL
        speed = min(4.0, max(0.25, float(speed or 1.0) * style.speed))
        options: dict = {"length_scale": 1.0 / speed, "volume": style.volume}
        if style.noise_scale is not None:
            options["noise_scale"] = style.noise_scale
        if style.noise_w_scale is not None:
            options["noise_w_scale"] = style.noise_w_scale
        return SynthesisConfig(**options)

    @staticmethod
    def resolve_style(style: str = "") -> VoiceStyle:
        """Validate a request-level style before a streaming response starts."""
        return resolve_style(style)


def float_to_pcm16(audio: np.ndarray) -> bytes:
    """Encode normalized float audio as little-endian signed 16-bit PCM."""
    clipped = np.clip(audio, -1.0, 1.0)
    return (clipped * 32767.0).astype("<i2").tobytes()


tts_service = TTSService()
