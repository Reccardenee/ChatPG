# Feature Requirements

## Character Creation
- System must support manual creation, JSON import, PDF import, YAML import, Markdown import.
- Import must extract: name, race, class, alignment, personality traits, background.

## Conversation Engine
- System must support single NPC chat, multiple NPCs, group chat, session persistence.
- Session state must survive server restarts.

## Memory
- Short term memory (last 20 messages).
- Scene memory (current encounter).
- Campaign memory (long-term facts).
- Relationship memory (per-entity trust/fear/respect).
- Emotional memory (emotionally significant events).

## Voice
- TTS must support per-character voice assignment.
- STT must support real-time transcription.
- Voice pipeline: Microphone -> STT -> NPC Engine -> TTS -> Audio Output.

## Multi-Agent
- Router distributes messages to active NPCs.
- Each NPC produces a speak/no-speak decision with priority.
- Only highest priority NPCs respond.

## Plugin SDK
- Plugins can hook into: before/after prompt, before/after generation, memory creation.
- Plugin interface: `class Plugin: name, initialize(), shutdown()`.
