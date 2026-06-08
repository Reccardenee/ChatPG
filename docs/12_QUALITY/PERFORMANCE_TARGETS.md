# Performance Targets

## Latency
- Model inference: < 5s (local small models), < 2s (API models)
- Memory retrieval: < 200ms
- Character import: < 60s (including PDF parsing)

## Memory
- Local mode should run on 16GB RAM systems
- Qdrant vector index should stay under 2GB for typical campaign
- PostgreSQL should stay under 1GB for 100+ hours of gameplay

## Throughput
- Support 10+ simultaneous NPCs in single scene
- Support 50+ concurrent sessions
