# Vector Schema

## Collection: memories

| Field       | Type           |
| ----------- | -------------- |
| id          | UUID           |
| character_id | UUID          |
| memory_type | TEXT           |
| embedding   | FLOAT[] (768d) |
| importance  | FLOAT           |
| timestamp   | TIMESTAMP       |
| metadata    | JSONB          |

## Collection: characters

| Field       | Type           |
| ----------- | -------------- |
| id          | UUID           |
| embedding   | FLOAT[] (768d) |
| metadata    | JSONB          |

## Collection: lore

| Field       | Type           |
| ----------- | -------------- |
| id          | UUID           |
| source      | TEXT           |
| chunk_index | INTEGER         |
| embedding   | FLOAT[] (768d) |
| metadata    | JSONB          |

## Retrieval

Hybrid search combining:
- Vector similarity (cosine distance)
- Metadata filtering (character_id, memory_type)
- Recency boost (time decay)
