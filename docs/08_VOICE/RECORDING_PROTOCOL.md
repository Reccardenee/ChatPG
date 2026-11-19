# Roleplay STT recording protocol

P1-6 is proxy-validated only. LibriSpeech measures read audiobook speech, not the
fantasy dialogue, invented names and scene prosody ARE users actually speak. This
protocol produces the small human corpus needed before claiming roleplay
acceptance or changing the default Whisper model.

## Goal and size

Collect **30–50 clips** of 3–8 seconds each, from at least **6 speakers**. One
speaker per clip; no overlapping dialogue. A corpus of 40 clips with roughly
250–400 reference words and 30+ labeled proper names is enough to compare prompt
on/off and `small`/`base`/`medium` without pretending the result generalizes
beyond the recorded set.

The corpus is not a benchmark for general STT quality. It answers one question:
does the scene-aware prompt recover the names and places that matter to roleplay?

## What to record

- Short in-character lines, not audiobook prose. Read from a script written for
  this corpus; do not improvise personal information.
- Include invented character names, fantasy places and invented terms in most
  clips. Use the spellings roleplay will use; the label list must match exactly.
- Cover these conditions:
  - **clean** — close microphone, quiet room;
  - **quiet** — same room, speaker at low volume or microphone further away;
  - **noisy** — add steady background noise such as a fan, café murmur or white
    noise at a level where a human can still transcribe the line.
- Include a few emotional or fast lines (`angry`, `whispered`, `excited`) and a
  few lines with names close together. Do not add music or sound effects.
- Avoid real people's names, addresses, health details or anything else that
  would make the audio sensitive. Fictional scripts only.

## Recording

- Use a phone voice recorder, a headset or a USB microphone. 16 kHz or higher,
  mono or stereo, WAV/FLAC/OGG/WebM is fine; faster-whisper decodes via PyAV.
- Leave 0.3–0.5 s of silence before and after the line. Do not clip the peaks.
- Do not denoise or normalize clips differently per condition beyond what the
  recorder does automatically.
- Record one take per clip. If a take has a cough, dog bark or a wrong word,
  discard and rerecord it rather than editing the audio.
- Name files by anonymous speaker and condition, for example
  `spk-a_clean_01.wav`, not by a real name.

## Consent and storage

- Record only volunteers who understand the clips will be used to evaluate local
  speech recognition. Keep consent records outside the repository.
- Store audio and derived manifests under `.research/voice/roleplay/`, which is
  gitignored. Never commit recordings, transcripts with personal data, or voice
  models.
- Do not upload the corpus to a hosted service. The eval runs locally.

## Transcripts and labels

Write one JSON object per line:

```json
{"id":"rp-001","audio":"spk-a_clean_01.wav","reference":"Lysandra, the Vaire gate is open.","names":["Lysandra","Vaire"],"speaker":"spk-a","condition":"clean","scene":"The Vaire gate","terms":["Vaire gate"]}
```

- `reference` is the exact line that was read, including punctuation. WER
  normalization lowercases, strips punctuation and collapses whitespace.
- `names` lists the proper names the prompt should recover. Use the intended
  spelling, including names the speaker stumbles over.
- `condition` is `clean`, `quiet` or `noisy`; `speaker` groups clips for the
  report. `scene` and `terms` feed the generated prompt; `prompt` overrides it.
- Keep a `manifest.jsonl` in the corpus directory. Relative `audio` paths resolve
  against the manifest's directory.

## Running the comparison

From `backend/`:

```powershell
.venv\Scripts\python.exe -m evals run voice `
  --manifest ..\.research\voice\roleplay\manifest.jsonl `
  --whisper-models small,base,medium --prompt-mode both `
  --out ..\.research\evals\p1-6-roleplay
```

Run the same manifest with the neutral `Names and places: ` prefix if you want a
prompt-prefix ablation; production uses `Roleplay dialogue. Names and places: `.
`medium` is a ~1.5 GB download and is not cached by default.

Record in the report:

- corpus-level WER and labeled-name error rate per model and prompt mode;
- per-speaker and per-condition breakdowns, with clip counts;
- mean latency and the machine/CPU settings;
- a short qualitative list of recurring errors, separated into names, ordinary
  words and hallucinations.

## Acceptance

The P1-6 target is: prompt-on name recovery improves over prompt-off on this
corpus, and the low-confidence/VAD signals remain useful on real takes. Keep
`small` as the default unless the roleplay table clearly justifies a change;
LibriSpeech already favors `small` over `base`, and `medium` must earn its
latency cost. Report the result as **roleplay-corpus evidence**, not as a
generalization to every accent, microphone or roleplay style.

If recordings are unavailable, leave the acceptance open. Do not present
LibriSpeech numbers as roleplay acceptance.
