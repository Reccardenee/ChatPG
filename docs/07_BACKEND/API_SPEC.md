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

- `GET /memories/character/{character_id}` (optional `memory_type` filter)
- `GET /memories/{memory_id}`
- `PUT /memories/{memory_id}`
- `DELETE /memories/{memory_id}`

## Voice

- `GET /voices`
- `POST /tts` with `{ "text": "...", "voice": "optional preset" }`
- `POST /stt` as a multipart audio upload. Optional form fields:
  `character_id`, `scene_id`, `session_id`. The response keeps `text` and adds
  `duration_seconds`, `speech_seconds`, `vad_passed`, `low_confidence`,
  `language`, `language_probability`, `initial_prompt`, `model`, and
  `segments` (`start`, `end`, `text`, `avg_logprob`, `no_speech_prob`,
  `compression_ratio`).
