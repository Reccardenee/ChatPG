# Performance Targets

## Latency

- Model inference: < 5 s for local small models, < 2 s for hosted APIs
- Memory retrieval: < 200 ms for a typical campaign corpus
- Character import: < 60 s including PDF parsing
- TTS first streamed chunk: < 1 s after the request (measured mean 425 ms on the
  local benchmark; see `docs/08_VOICE/TTS.md`)
- Full short TTS utterance: ~1 s after warm-up; first load of a voice is slower

## Memory

- Local mode should run on 16 GB RAM systems
- SQLite database should stay under 2 GB for a typical campaign
- Embeddings are 384-d JSON arrays on row; there is no separate vector index
- Chat history is bounded in memory; the database grows with messages, memories,
  documents and extracted facts

## Throughput

- Target 10+ NPCs in a single scene
- Target 50+ concurrent sessions; SQLite writes serialize, so this is a target,
  not a measured guarantee
