# Speech-to-Text

## Options
- **Whisper.cpp** — lightweight, local. Recommended for MVP.
- **Faster-Whisper** — faster inference, slightly heavier.

## Current implementation
- Faster-Whisper handles local transcription.
- Silero VAD avoids transcribing silent audio.
- The UI uses recorded audio input; continuous push-to-talk and automatic
  language detection remain future work.
