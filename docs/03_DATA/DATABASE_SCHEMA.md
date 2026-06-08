# Database Schema

## Characters

| Field            | Type      |
| ---------------- | --------- |
| id               | UUID      |
| name             | TEXT      |
| race             | TEXT      |
| class            | TEXT      |
| alignment        | TEXT      |
| personality      | JSONB     |
| scope            | JSONB     |
| guardrails_config| JSONB     |
| created_at       | TIMESTAMP |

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
