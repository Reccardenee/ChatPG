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
- The chat composer sends `character_id`, `scene_id` and `session_id`, inserts
  the transcript, and shows a dismissible warning when VAD found no speech or
  the decoder was unsure. Recording is push-to-talk; continuous capture and
  automatic language selection remain future work.
- `python -m evals run voice` measures WER and proper-name recovery on a
  gitignored JSONL manifest. LibriSpeech dev-clean is an external read-speech
  proxy, not a substitute for human roleplay/fantasy recordings.

## Acceptance status

P1-6 is **proxy-validated only**. The scene-aware prompt fixed every labeled
name failure on the 40-clip LibriSpeech proxy. WER was unchanged for `base`,
moved by +3 word errors out of 700 for `small`, and fell from 6.86% to 4.57% for
`medium`; the medium gain is mostly one repetition hallucination that the prompt
removed. `medium` had the lowest prompt-on WER, but its warm clips took about 6 s
versus about 1.5 s for `small`. The default stays `small` until roleplay
acceptance or a latency budget justifies a change. That is evidence for the
prompt, not roleplay acceptance. Human roleplay/fantasy recordings with labeled
proper names are unavailable, so the acceptance stays open rather than pending.

See `RECORDING_PROTOCOL.md` for the corpus design, consent/storage rules,
manifest fields and acceptance criteria. Do not commit recordings or downloaded
voice models.
