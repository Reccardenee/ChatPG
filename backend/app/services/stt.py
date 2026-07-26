import io
from typing import Optional

import numpy as np

from app.config import settings


class STTService:
    def __init__(self):
        self._model = None
        self._model_size = settings.whisper_model_size
        self._vad_model = None

    def _load_vad(self):
        if self._vad_model is None:
            import silero_vad
            self._vad_model = silero_vad.load_silero_vad()
        return self._vad_model

    def _has_speech(self, audio: np.ndarray, sample_rate: int) -> bool:
        model = self._load_vad()
        import silero_vad
        data_16k = self._resample(audio, sample_rate, 16000) if sample_rate != 16000 else audio
        speech_ts = silero_vad.get_speech_timestamps(
            data_16k, model, return_seconds=True, threshold=0.5
        )
        return len(speech_ts) > 0

    def _decode_audio(self, audio_bytes: bytes) -> tuple[np.ndarray, int]:
        import av
        container = av.open(io.BytesIO(audio_bytes))
        frames = []
        in_sr = None
        for stream in container.streams:
            if stream.type == "audio":
                in_sr = stream.sample_rate
                for frame in container.decode(stream):
                    frames.append(frame.to_ndarray())
        if not frames or in_sr is None:
            raise ValueError("No audio stream found")
        audio = np.concatenate(frames, axis=1)[0]
        audio = audio.astype(np.float32)
        return audio, in_sr

    def _resample(self, data: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
        if orig_sr == target_sr:
            return data
        import librosa
        return librosa.resample(data, orig_sr=orig_sr, target_sr=target_sr)

    def transcribe(self, audio_bytes: bytes) -> str:
        from faster_whisper import WhisperModel
        if self._model is None:
            self._model = WhisperModel(
                self._model_size,
                device="cpu",
                compute_type=settings.whisper_compute_type,
            )
        data, sr = self._decode_audio(audio_bytes)

        if not self._has_speech(data, sr):
            return ""

        data = self._resample(data, sr, 16000)
        kw = {"beam_size": 5, "no_speech_threshold": settings.whisper_no_speech_threshold}
        if settings.whisper_language and settings.whisper_language != "auto":
            kw["language"] = settings.whisper_language
        segments, _ = self._model.transcribe(data, **kw)
        return " ".join(seg.text for seg in segments)


stt_service = STTService()
