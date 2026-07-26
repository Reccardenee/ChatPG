# Text-to-Speech

## Options
- **Piper** — lightweight, local, fast. Recommended for MVP.
- **Kokoro** — higher quality, more resource intensive.
- **XTTS-v2** — voice cloning capable.

## Current implementation
- Piper is used for local synthesis and voices are assigned per character.
- Voice models download on demand if they are not already present.
- Speed and pitch controls are reserved for a later pass.
