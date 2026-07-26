# Voice Architecture

## Pipeline

```
Microphone

    ↓

STT
 (Whisper.cpp / Faster-Whisper)

    ↓

NPC Engine

    ↓

TTS
 (Piper / Kokoro / XTTS-v2)

    ↓

Audio Output
```

## Status
Implemented with Faster-Whisper STT, Silero VAD, and Piper TTS. The Streamlit
chat page supports microphone input and per-character voice output. Kokoro and
XTTS-v2 remain future provider options.
