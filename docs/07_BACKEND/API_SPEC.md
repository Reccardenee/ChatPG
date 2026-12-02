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

## Character goals

- `GET /characters/{character_id}/goals` — active goals by default; optional
  `scene_id` returns that scene's goals plus persistent goals, and
  `include_inactive=true` includes achieved/abandoned goals.
- `POST /characters/{character_id}/goals` with
  `{ "text": "...", "scene_id": null, "priority": "normal", "secret": true }`.
  `scene_id` is null for persistent goals; a non-null scene requires the
  character to be a participant. `priority` is `low`, `normal` or `high`.
- `PATCH /goals/{goal_id}` — update `text`, `priority`, `secret` or `status`
  (`active`, `achieved`, `abandoned`).
- `DELETE /goals/{goal_id}`

Active goals are added to the prompt as an untrusted block, scene-local first.
Private goals carry an instruction not to state them verbatim or admit they are
goals. Deleting a scene deletes its scene-local goals; persistent goals remain.

## Chat and messages

`POST /chat` accepts a `character_id`, `message`, and optional `session_id`,
`scene_id`, `provider`, `model`, and `target_npc`. `model` is forwarded to the
selected provider; `base_url` stays server-side. When the selected scene contains
multiple characters, the router chooses the addressed NPC (or the most relevant
participant). `GET /messages/{session_id}` returns persisted messages.

The response also includes `provider`, `model`, `guardrail_blocked`,
`fallback_used`, and `usage` (`prompt_tokens`, `completion_tokens`,
`total_tokens`, `calls`, `source`). `provider` and `model` are null for commands
and guardrail-blocked turns that never called a model. `guardrail_blocked` is
true when a guardrail produced the reply instead of the character, and `intent`
then names the category that fired. `source` is `provider`, `estimated`, or
`mixed`: exact provider counts are used when supplied, and the char/4 estimate
fills any gap.

Provider calls retry transient failures (`LLM_RETRIES`, `LLM_RETRY_BACKOFF`); a
stream retries only before its first token. `LLM_FALLBACK_PROVIDERS` is an
explicit opt-in chain used only when the request names neither `provider` nor
`model`; `fallback_used` reports when it answered. A request that names a
provider fails with 503 rather than switching backends. `/chat/stream` emits the
same `ChatResponse` in its final `done` event. Configuration and the full
fallback policy are in `PROVIDERS.md`.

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

`POST`/`PUT` accept `secret` (default false). Retrieval is always scoped to one
character, so another character never receives the memory. A secret memory is
retrieved for its owner but the prompt labels it `[private]` and instructs the
character not to state it verbatim or admit knowing it unless it deliberately
reveals it. Editors (the model's UPDATE path) preserve an existing secret flag
unless the caller overrides it.

## Documents / lorebook

- `POST /documents/preview` with `{ "title": "...", "text": "..." }` returns the
  chunk plan without persisting.
- `POST /documents/preview/upload` accepts a multipart `file` and returns the same
  preview. Supports `.txt`, `.md`, `.markdown`, and text-based `.pdf`; other
  types return 415.
- `GET /documents/character/{character_id}` lists document summaries.
- `POST /documents/character/{character_id}` ingests `{ "title": "...", "text": "...", "secret": false }`.
- `POST /documents/character/{character_id}/upload` ingests multipart `file` with
  optional form fields `title` and `secret`.
- `GET /documents/{document_id}` returns the summary plus chunks and sources.
- `DELETE /documents/{document_id}` removes the document, its chunks, and its
  source records.

The response includes `source_kind` (`paste` or `upload`), `source_name`,
`page_count`, `chunk_count`, `content_chars`, `secret`, and per-chunk `locator`
values. A secret document is retrieved only for its owning character and its
excerpts are labelled `[private]` with a no-quote instruction. Deleting a
character also deletes that character's documents.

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
