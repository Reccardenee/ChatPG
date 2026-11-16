import io
import threading

import numpy as np

from app.config import settings

TARGET_SAMPLE_RATE = 16000


class STTService:
    def __init__(self):
        self._model = None
        self._vad_model = None
        self._lock = threading.Lock()

    def _load_vad(self):
        if self._vad_model is None:
            import silero_vad
            self._vad_model = silero_vad.load_silero_vad()
        return self._vad_model

    def _load_whisper(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                settings.whisper_model_size,
                device="cpu",
                compute_type=settings.whisper_compute_type,
            )
        return self._model

    def _has_speech(self, audio: np.ndarray) -> bool:
        import silero_vad
        speech_ts = silero_vad.get_speech_timestamps(
            audio, self._load_vad(), sampling_rate=TARGET_SAMPLE_RATE,
            return_seconds=True, threshold=settings.vad_threshold,
        )
        return len(speech_ts) > 0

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

    def transcribe(self, audio_bytes: bytes) -> str:
        data = self._decode_audio(audio_bytes)
        with self._lock:
            if not self._has_speech(data):
                return ""
            kw = {"beam_size": 5, "no_speech_threshold": settings.whisper_no_speech_threshold}
            if settings.whisper_language and settings.whisper_language != "auto":
                kw["language"] = settings.whisper_language
            segments, _ = self._load_whisper().transcribe(data, **kw)
            return " ".join(seg.text.strip() for seg in segments).strip()


stt_service = STTService()
