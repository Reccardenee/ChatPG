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
Implemented with Faster-Whisper STT, Silero VAD, and Piper TTS. The React chat
page supports microphone input and per-character voice output (voice, speed and
a prosody style preset); streamed TTS starts on the first synthesized sentence
and stops when the user records or sends a turn. Kokoro and XTTS-v2 remain
future provider options.
