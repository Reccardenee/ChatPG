# Milestones

## M1 — Core Engine (MVP)
- FastAPI backend skeleton
- Character CRUD + import
- Structured persona prompt (traits, voice, goals, relationships, style references)
- Single-NPC chat via Ollama
- Working memory (last 20 messages)
- In-process embedding store for memories (SQLite rows, cosine in Python)
- SQLite for persistence

## M2 — Memory & Persistence
- Scene and campaign memory
- Hierarchical retrieval
- Memory extraction from conversation
- Session management
- OpenAI/Anthropic provider support

## M3 — Guardrails & Multi-NPC
- Intent classifier (player message classification)
- DM override commands (/act, /say, /narrate, /ooc, /retry, /scene, /inject, /strictness, /character, /help)
- Response validator (NPC output check)
- Convincing engine (plausibility evaluation for convincing_attempt)
- Per-character guardrails config
- Scored speaker selection for multi-NPC conversations
- Scene-beat termination and speaker-decision logging

## M4 — Voice (implemented)
- TTS integration (Piper)
- STT integration (Whisper.cpp)
- Per-character voice assignment
- Voice pipeline (mic → STT → NPC Engine → TTS → audio)
- Scene-aware STT initial prompt and low-confidence/VAD observability

## M5 — UI & Integrations (partially implemented)
- Web frontend polish
- Foundry VTT integration (planned)
- Roll20 integration (planned)
- Memory editing tools
- Plugin SDK (planned)

## M6 — Advanced
- Voice cloning
- Autonomous NPC actions
- NPC-to-NPC simulation
- Discord integration
- Mobile apps
