# API Specification

The API is served on `http://localhost:8000` by default. Interactive OpenAPI
documentation is available at `/docs` while the backend is running.

## Health

- `GET /health` — backend availability
- `GET /health/llm` — configured provider availability

## Characters and imports

- `POST /characters`
- `GET /characters`
- `GET /characters/{character_id}`
- `PUT /characters/{character_id}`
- `DELETE /characters/{character_id}`
- `POST /characters/import` — upload JSON, YAML, Markdown, or a text-based PDF

## Chat and messages

`POST /chat` accepts a `character_id`, `message`, and optional `session_id`,
`scene_id`, `provider`, `model`, and `target_npc`. `model` is forwarded to the
selected provider; `base_url` stays server-side. When the selected scene contains
multiple characters, the router chooses the addressed NPC (or the most relevant
participant). `GET /messages/{session_id}` returns persisted messages.

The response also includes `provider`, `model`, `fallback_used`, and `usage`
(`prompt_tokens`, `completion_tokens`, `total_tokens`, `calls`, `source`).
`provider` and `model` are null for commands and guardrail-blocked turns that
never called a model. `source` is `provider`, `estimated`, or `mixed`: exact
provider counts are used when supplied, and the char/4 estimate fills any gap.

Provider calls retry transient failures (`LLM_RETRIES`, `LLM_RETRY_BACKOFF`); a
stream retries only before its first token. `LLM_FALLBACK_PROVIDERS` is an
explicit opt-in chain used only when the request names neither `provider` nor
`model`; `fallback_used` reports when it answered. A request that names a
provider fails with 503 rather than switching backends. `/chat/stream` emits the
same `ChatResponse` in its final `done` event.

## Scenes

- `POST /scenes`
- `GET /scenes/character/{character_id}`
- `GET /scenes/{scene_id}`
- `PUT /scenes/{scene_id}`
- `POST /scenes/{scene_id}/start`
- `POST /scenes/{scene_id}/end`
- `POST /scenes/{scene_id}/characters?character_id={character_id}`
- `GET /scenes/{scene_id}/characters`

## Memories

- `GET /memories/character/{character_id}` (optional `memory_type` filter, `q` search)
- `POST /memories/character/{character_id}`
- `GET /memories/{memory_id}`
- `PUT /memories/{memory_id}`
- `DELETE /memories/{memory_id}`

## Documents / lorebook

- `POST /documents/preview` with `{ "title": "...", "text": "..." }` returns the
  chunk plan without persisting.
- `POST /documents/preview/upload` accepts a multipart `file` and returns the same
  preview. Supports `.txt`, `.md`, `.markdown`, and text-based `.pdf`; other
  types return 415.
- `GET /documents/character/{character_id}` lists document summaries.
- `POST /documents/character/{character_id}` ingests `{ "title": "...", "text": "..." }`.
- `POST /documents/character/{character_id}/upload` ingests multipart `file` with
  optional form field `title`.
- `GET /documents/{document_id}` returns the summary plus chunks and sources.
- `DELETE /documents/{document_id}` removes the document, its chunks, and its
  source records.

The response includes `source_kind` (`paste` or `upload`), `source_name`,
`page_count`, `chunk_count`, `content_chars`, and per-chunk `locator` values.
Deleting a character also deletes that character's documents.

## Voice

- `GET /voices`
- `POST /tts` with
  `{ "text": "...", "voice": "optional preset", "speed": 1.0, "style": "whisper" }`
  returns one complete WAV. `style` is optional and defaults to neutral; the
  allowed values are `neutral`, `whisper`, `soft`, `loud`, `excited`, `angry`,
  `sad` and `calm`.
- `POST /tts/stream` takes the same body and returns `text/event-stream`:
  `start` (`voice`, `style`), one or more `audio` events (`index`,
  `sample_rate`, `duration_seconds`, base64 little-endian PCM16 `pcm`), then
  `done`. A synthesis failure after the headers is an `error` event.
- Both TTS endpoints also parse inline tags in `text`: `[whisper]`, `[soft]`,
  `[loud]`, `[excited]`, `[angry]`, `[sad]`, `[calm]`, `[neutral]`. A tag
  applies until the next tag and is removed before synthesis. Other bracketed
  annotations are stripped but do not change the style.
- `POST /stt` as a multipart audio upload. Optional form fields:
  `character_id`, `scene_id`, `session_id`. The response keeps `text` and adds
  `duration_seconds`, `speech_seconds`, `vad_passed`, `low_confidence`,
  `language`, `language_probability`, `initial_prompt`, `model`, and
  `segments` (`start`, `end`, `text`, `avg_logprob`, `no_speech_prob`,
  `compression_ratio`).
