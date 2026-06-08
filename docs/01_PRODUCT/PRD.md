# Product Requirements Document

## Product Name

AI Roleplay Engine (ARE)

## Elevator Pitch

A local-first framework for creating persistent AI characters with hierarchical memory, document-based personas, voice interaction, and multi-agent orchestration for tabletop RPGs.

## Product Goals

### G1 — Character Consistency
NPCs should remain believable for entire campaigns.

### G2 — Long-term Memory
Characters remember events months later.

### G3 — Model Agnostic
Works with Ollama, LM Studio, OpenAI, Anthropic, OpenRouter.

### G4 — Offline Capability
Entire system runs locally on consumer hardware.

### G5 — Extensibility
Everything is pluggable via plugin SDK.

## Functional Requirements

### Character Creation (MVP)
- Manual creation
- JSON import
- YAML import
- Markdown import
- PDF import

### Conversation Engine (MVP)
- Single NPC chat
- Session persistence

### Conversation Engine (Phase 2)
- Multiple NPCs
- Group chat

### Memory (MVP)
- Working memory
- Campaign memory
- Scene memory

### Memory (Phase 2)
- Relationship memory
- Emotional memory

### Voice (Phase 2)
- TTS
- STT
- Per-character voice assignment

### VTT Integration (Phase 3)
- Foundry: import actors, sync journals, NPC chat window
- Roll20: character import, chat integration
