# Text-to-Speech

## Options
- **Piper** — lightweight, local, fast. Recommended for MVP.
- **Kokoro** — higher quality, more resource intensive.
- **XTTS-v2** — voice cloning capable.

## Current implementation
- Piper is used for local synthesis and voices are assigned per character.
- Voice models download on demand if they are not already present.
- Speed is adjustable per character (`voice_speed`, clamped 0.25–4.0). Pitch
  control is not implemented.
- Style is adjustable per character (`voice_style`) and defaults to neutral.
  The presets are `neutral`, `whisper`, `soft`, `loud`, `excited`, `angry`,
  `sad` and `calm`. Piper exposes no pitch control, so a preset only maps to
  speaking rate, volume and the two noise parameters (`noise_scale`,
  `noise_w_scale`). This is a deliberate first step, not full expressiveness.
- `POST /tts` returns one complete WAV. It is still used for the character
  editor's voice preview.
- `POST /tts/stream` streams Server-Sent Events as Piper produces sentence-sized
  chunks:
  - `start` names the voice and style and is sent before model loading finishes;
  - `audio` carries `index`, `sample_rate`, `duration_seconds` and base64
    little-endian PCM16;
  - `done` ends the stream; a post-header failure is an `error` event.
- Both endpoints parse inline tags in the text: `[whisper]`, `[soft]`, `[loud]`,
  `[excited]`, `[angry]`, `[sad]`, `[calm]` and `[neutral]`. A tag applies
  until the next tag and is stripped before synthesis. Other bracketed
  annotations (for example `[laughs]`) are also stripped but do not change the
  style; bracketed words are treated as control syntax, not spoken text.
- A request-level `style` is the default for untagged text; inline tags override
  it. Styled segments are synthesized separately with a 0.12 s gap when a tag
  splits the reply. The character's `voice_speed` still multiplies the style's
  speed.
- The chat's **Read aloud** action uses the stream. The frontend schedules PCM
  chunks with the Web Audio API, so the first sentence starts while the rest of
  the reply is still being synthesized. Starting a recording or sending a turn
  stops playback (barge-in).
- There is no SSML, pitch control, voice cloning, diarization, or audio cache
  yet. The model is not currently prompted to emit style tags; the tag contract
  exists so a later prompt or an imported transcript can use it without another
  backend change.

## Measured latency

`python -m evals run voice-latency --repeats 3` writes a versioned report under
`.research/evals/`. It is a benchmark, not a pass/fail gate: absolute numbers
depend on the CPU and on whether the model is already warm.

Recorded 2026-11-21 on the development machine with `en_US-lessac-medium`:

| Line | Audio (s) | First streamed chunk | Full WAV |
|---|---|---|---|
| short (19 chars) | 1.40 | 250 ms | 233 ms |
| medium (101 chars) | 5.35 | 536 ms | 520 ms |
| multi (199 chars, 3 sentences) | 10.16 | 365 ms | 1174 ms |
| long (459 chars) | 23.21 | 548 ms | 2244 ms |

- Mean first streamed chunk: **425 ms**.
- Mean full-blob synthesis: **1043 ms**.
- Cold model load: **2558 ms**. The first playback after a backend start still
  pays this; subsequent playback does not.
- Streaming mainly helps multi-sentence replies: first audio arrives about
  0.8 s earlier on the 3-sentence line and about 1.7 s earlier on the long line.

The benchmark covers text-to-speech only. End-to-end voice latency also includes
Whisper transcription after recording, which is measured separately by the voice
eval and remains dominated by the `small` model's warm runtime (~1.5 s).
