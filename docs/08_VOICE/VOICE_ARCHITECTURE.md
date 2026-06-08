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
Planned (Phase 2).
