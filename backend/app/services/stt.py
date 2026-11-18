"""Speech-to-text with a scene-aware initial prompt and observable segments."""
from __future__ import annotations

import io
import logging
import threading
from dataclasses import dataclass
from typing import Optional

import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)

TARGET_SAMPLE_RATE = 16000


@dataclass(frozen=True)
class STTSegment:
    """One decoder segment with the confidence signals faster-whisper exposes."""

    start: float
    end: float
    text: str
    avg_logprob: float = 0.0
    no_speech_prob: float = 0.0
    compression_ratio: float = 0.0

    @property
    def duration_seconds(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> dict:
        return {
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "text": self.text,
            "avg_logprob": round(self.avg_logprob, 4),
            "no_speech_prob": round(self.no_speech_prob, 4),
            "compression_ratio": round(self.compression_ratio, 4),
        }


@dataclass(frozen=True)
class STTResult:
    """Transcript plus the metadata needed to tell silence from misrecognition."""

    text: str
    duration_seconds: float
    speech_seconds: float
    vad_passed: bool
    segments: tuple[STTSegment, ...] = ()
    language: str = ""
    language_probability: float = 0.0
    low_confidence: bool = False
    initial_prompt: str = ""
    model: str = ""

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "duration_seconds": round(self.duration_seconds, 3),
            "speech_seconds": round(self.speech_seconds, 3),
            "vad_passed": self.vad_passed,
            "low_confidence": self.low_confidence,
            "language": self.language,
            "language_probability": round(self.language_probability, 4),
            "initial_prompt": self.initial_prompt,
            "model": self.model,
            "segments": [segment.to_dict() for segment in self.segments],
        }


class STTService:
    def __init__(
        self,
        model_size: Optional[str] = None,
        compute_type: Optional[str] = None,
    ):
        self._model = None
        self._vad_model = None
        self._lock = threading.Lock()
        self._model_size = model_size
        self._compute_type = compute_type

    @property
    def model_size(self) -> str:
        return self._model_size or settings.whisper_model_size

    def _load_vad(self):
        if self._vad_model is None:
            import silero_vad
            self._vad_model = silero_vad.load_silero_vad()
        return self._vad_model

    def _load_whisper(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                self.model_size,
                device="cpu",
                compute_type=self._compute_type or settings.whisper_compute_type,
            )
        return self._model

    def _speech_spans(self, audio: np.ndarray) -> list[dict]:
        import silero_vad
        return list(silero_vad.get_speech_timestamps(
            audio, self._load_vad(), sampling_rate=TARGET_SAMPLE_RATE,
            return_seconds=True, threshold=settings.vad_threshold,
        ))

    @staticmethod
    def _speech_seconds(spans: list[dict]) -> float:
        return sum(
            max(0.0, float(span["end"]) - float(span["start"])) for span in spans
        )

    @staticmethod
    def _decode_audio(audio_bytes: bytes) -> np.ndarray:
        """Decode any container/codec PyAV understands (wav, webm/opus, ogg,
        mp3...) to mono float32 PCM in [-1, 1] at 16 kHz."""
        import av
        resampler = av.AudioResampler(format="flt", layout="mono", rate=TARGET_SAMPLE_RATE)
        chunks = []
        with av.open(io.BytesIO(audio_bytes)) as container:
            if not container.streams.audio:
                raise ValueError("No audio stream found")
            for frame in container.decode(audio=0):
                for out in resampler.resample(frame):
                    chunks.append(out.to_ndarray().reshape(-1))
            for out in resampler.resample(None):  # flush
                chunks.append(out.to_ndarray().reshape(-1))
        if not chunks:
            raise ValueError("The audio stream is empty")
        return np.concatenate(chunks).astype(np.float32)

    @staticmethod
    def _transcribe_kwargs(initial_prompt: str) -> dict:
        kwargs = {
            "beam_size": 5,
            "no_speech_threshold": settings.whisper_no_speech_threshold,
        }
        if settings.whisper_language and settings.whisper_language != "auto":
            kwargs["language"] = settings.whisper_language
        if initial_prompt:
            kwargs["initial_prompt"] = initial_prompt
        return kwargs

    def transcribe(self, audio_bytes: bytes, initial_prompt: str = "") -> str:
        """Backwards-compatible text-only API used by older callers."""
        return self.transcribe_detailed(audio_bytes, initial_prompt=initial_prompt).text

    def transcribe_detailed(
        self, audio_bytes: bytes, initial_prompt: str = ""
    ) -> STTResult:
        data = self._decode_audio(audio_bytes)
        duration = len(data) / TARGET_SAMPLE_RATE
        with self._lock:
            spans = self._speech_spans(data)
            speech_seconds = self._speech_seconds(spans)
            if speech_seconds < settings.vad_min_speech_seconds:
                logger.info(
                    "STT vad_rejected duration=%.2fs speech=%.2fs spans=%d",
                    duration, speech_seconds, len(spans),
                )
                return STTResult(
                    text="",
                    duration_seconds=duration,
                    speech_seconds=speech_seconds,
                    vad_passed=False,
                    initial_prompt=initial_prompt,
                    model=self.model_size,
                )

            logger.info(
                "STT vad_passed duration=%.2fs speech=%.2fs spans=%d",
                duration, speech_seconds, len(spans),
            )
            segments, info = self._load_whisper().transcribe(
                data, **self._transcribe_kwargs(initial_prompt)
            )
            collected = tuple(
                STTSegment(
                    start=float(segment.start),
                    end=float(segment.end),
                    text=segment.text.strip(),
                    avg_logprob=float(segment.avg_logprob),
                    no_speech_prob=float(segment.no_speech_prob),
                    compression_ratio=float(segment.compression_ratio),
                )
                for segment in segments
                if segment.text.strip()
            )

        text = " ".join(segment.text for segment in collected).strip()
        low_confidence = any(
            segment.avg_logprob < settings.whisper_low_avg_logprob
            or segment.no_speech_prob > settings.whisper_high_no_speech_prob
            for segment in collected
        )
        language = str(getattr(info, "language", "") or "")
        language_probability = float(getattr(info, "language_probability", 0.0) or 0.0)
        if low_confidence:
            logger.warning(
                "STT low_confidence model=%s duration=%.2fs chars=%d "
                "min_logprob=%.3f max_no_speech=%.3f",
                self.model_size,
                duration,
                len(text),
                min((segment.avg_logprob for segment in collected), default=0.0),
                max((segment.no_speech_prob for segment in collected), default=0.0),
            )
        else:
            logger.info(
                "STT transcript model=%s duration=%.2fs speech=%.2fs chars=%d",
                self.model_size, duration, speech_seconds, len(text),
            )
        return STTResult(
            text=text,
            duration_seconds=duration,
            speech_seconds=speech_seconds,
            vad_passed=True,
            segments=collected,
            language=language,
            language_probability=language_probability,
            low_confidence=low_confidence,
            initial_prompt=initial_prompt,
            model=self.model_size,
        )


stt_service = STTService()
