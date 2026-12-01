# Database Schema

## Characters

| Field            | Type      |
| ---------------- | --------- |
| id               | UUID      |
| name             | TEXT      |
| race             | TEXT      |
| class            | TEXT      |
| alignment        | TEXT      |
| personality      | JSON      |
| scope            | JSON      |
| guardrails_config| JSON      |
| voice_preset     | TEXT      |
| voice_speed      | REAL      |
| voice_style      | TEXT      |
| created_at       | TIMESTAMP |

## Character goals

| Field        | Type      |
| ------------ | --------- |
| id           | UUID      |
| character_id | UUID      |
| scene_id     | UUID/null |
| text         | TEXT      |
| priority     | TEXT      |
| secret       | BOOLEAN   |
| status       | TEXT      |
| created_at   | TIMESTAMP |
| updated_at   | TIMESTAMP |

`scene_id` is null for persistent goals and set for scene-local goals.
Persistent goals survive scene changes; scene-local goals are deleted with their
scene. `priority` is `low`, `normal` or `high`; `status` is `active`, `achieved`
or `abandoned`.

## Relationships

| Field            | Type    |
| ---------------- | ------- |
| id               | UUID    |
| source_character | UUID    |
| target_entity    | UUID    |
| trust            | INTEGER |
| respect          | INTEGER |
| fear             | INTEGER |

## Sessions

| Field       | Type      |
| ----------- | --------- |
| id          | UUID      |
| campaign_id | UUID      |
| started_at  | TIMESTAMP |

## Messages

| Field      | Type |
| ---------- | ---- |
| id         | UUID |
| session_id | UUID |
| role       | TEXT |
| content    | TEXT |

## Memories

| Field        | Type  |
| ------------ | ----- |
| id           | UUID  |
| character_id | UUID  |
| memory_type  | TEXT  |
| importance   | FLOAT |
| summary      | TEXT  |

`memories` also carries provenance (`source`, `trust`, `source_message_id`,
`source_document_id`), validity metadata (`valid_from`, `valid_to`,
`superseded_by`) and a `secret` flag. Secret memories are retrieved only for
their owning character and labelled `[private]` in the prompt.

## Documents / lorebook

| Table | Purpose |
|---|---|
| `documents` | character-owned reference text, source summary, chunk count, secret flag |
| `document_chunks` | embedded retrieval units with a `locator` and JSON embedding |
| `document_sources` | immutable origin metadata: filename, MIME, bytes, SHA-256, pages |

See `LOREBOOK.md` for the ingestion and retrieval pipeline.
