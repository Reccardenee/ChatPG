# Memory Schema

```json
{
  "id": "...",
  "character_id": "...",
  "scene_id": null,
  "memory_type": "episodic",
  "importance": 0.9,
  "summary": "Player saved NPC",
  "content": "",
  "timestamp": "...",
  "valid_from": "...",
  "valid_to": null,
  "superseded_by": null,
  "source": "extraction",
  "trust": "untrusted",
  "secret": false
}
```

- `summary` is the prompt-visible fact; `content` stays out of chat prompts.
- `memory_type` is `episodic`, `semantic` or `procedural`.
- `valid_to`/`superseded_by` implement soft-close: an update writes a new row and
  closes the old one instead of deleting history.
- `source` is `extraction`, `manual` or `unknown`.
- `secret` keeps a memory available to its owner but marks it `[private]` in the
  prompt. Retrieval is character-scoped, so other characters never receive it.
- See `DATABASE_SCHEMA.md` and `VECTOR_SCHEMA.md` for storage and ranking.
