# AI Roleplay Engine (ARE)

Local-first framework for persistent AI NPCs and characters for TTRPGs.

## Core Features
- Character sheet import (PDF/JSON/Markdown)
- Hierarchical memory
- Local and API model support
- Multi-character conversations
- Voice support
- VTT integrations (secondary)
- Plugin architecture

## Documentation

- `USER_GUIDE.md` — screenshot walkthrough for players (also shipped as
  `USER_GUIDE.html` and `USER_GUIDE.pdf` in the Windows test release)
- `HOW_IT_WORKS.md` — engine tour from the browser down to the prompt, memory
  ranking and guardrails, plus which mechanisms came from research papers
- `../examples/sample-character.json` — importable character sheet
- `../examples/sample-lorebook.md` — pasteable lorebook document

```
00_VISION/         Product vision, strategy, market analysis
01_PRODUCT/        PRD, user stories, personas, feature requirements
02_ARCHITECTURE/   System architecture, components, event flow, deployment
03_DATA/           Database schema, vector schema, memory schema, lorebook corpus
04_AI/             Character engine, memory engine, RAG, prompt engine, orchestration
05_INTEGRATIONS/   Ollama, OpenAI, Foundry, Roll20, Discord
06_FRONTEND/       UX spec, design system, component library
07_BACKEND/        API spec, OpenAPI
08_VOICE/          TTS, STT, voice architecture
09_PLUGIN_SDK/     SDK spec, plugin lifecycle
10_SECURITY/       Security model, threat model
11_OPERATIONS/     Docker, observability
12_QUALITY/        Testing strategy, performance targets
13_DEVELOPMENT/    Coding standards, contributing guide, AI agent guide
14_ROADMAP/        Roadmap, milestones
```

The live stack is FastAPI + SQLite with in-process embeddings; there is no
Postgres, Qdrant, Redis or Docker deployment. Provider configuration and the
fallback policy are in `07_BACKEND/PROVIDERS.md`.

## Research

- `research/README.md` — corpus scope, counts and selection method
- `research/shortlist.md` — 25 deep reads plus alternates and supplemental picks
- `research/notes/README.md` — index of deep-read notes with verdicts, impact and effort
- `research/synthesis.md` — approved P0/P1/P2 fix/update/merge backlog
- `research/implementation-map.md` — paper methods mapped to the live ARE code
- `../backend/evals/README.md` — offline retrieval, write-policy, roleplay and judge eval harness
- `research/catalog.csv` — flat catalog of papers and engineering sources
- `research/queries.yaml` — reproducible track queries, seeds and quotas
