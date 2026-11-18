# Speech-to-Text

## Options
- **Whisper.cpp** — lightweight, local. Recommended for MVP.
- **Faster-Whisper** — faster inference, slightly heavier.

## Current implementation
- Faster-Whisper handles local transcription; the default model stays `small`
  until a real roleplay WER table justifies a change.
- Silero VAD avoids transcribing silent audio. Rejections log duration and
  detected speech duration, so "nobody spoke" is separate from "the transcript
  was wrong".
- `/stt` accepts optional `character_id`, `scene_id` and `session_id` form
  fields. The service builds a short Whisper `initial_prompt` from the active
  character, scene participants/name and recent proper nouns.
- Each response includes duration, speech duration, `vad_passed`,
  `low_confidence`, language, and per-segment `avg_logprob`,
  `no_speech_prob` and `compression_ratio`. Low-confidence segments are logged.
- The UI uses recorded audio input; continuous push-to-talk and automatic
  language detection remain future work.
- `python -m evals run voice` measures WER and proper-name recovery on a
  gitignored JSONL manifest. LibriSpeech dev-clean is an external read-speech
  proxy, not a substitute for human roleplay/fantasy recordings.
