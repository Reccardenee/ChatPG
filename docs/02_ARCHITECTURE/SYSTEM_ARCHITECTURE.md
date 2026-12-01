# System Architecture

## Overview

React frontend → FastAPI backend → prompt assembly with memory, lorebook and
goals → a local or hosted model provider. Memory extraction runs after the reply.

### Frontend

- React 19 + TypeScript + Vite
- TanStack Query for server state; Tailwind v4 CSS-first design tokens
- Programmatic routing registered in `frontend/src/route-tree.tsx`

### Backend

- FastAPI + SQLAlchemy
- SQLite by default (`DATABASE_URL`); no Postgres or external vector database
- Embeddings are computed in-process with `all-MiniLM-L6-v2`; vectors are stored
  as JSON text on the row and ranked in Python

### Storage

- `backend/are.db` by default (relative `DATABASE_URL` paths resolve against
  `backend/`)
- Tables: characters, scenes, messages, memories (+ FTS5 index), character
  goals, documents, document chunks, document sources
- No Alembic: `ensure_schema()` adds known columns and the FTS index on startup

### Model Providers

- koboldcpp (default, local)
- Ollama (local)
- OpenAI-compatible APIs
- Anthropic
- The provider is server-configured; `/chat` may select a model but never a
  client-supplied `base_url`. Fallback is explicit opt-in.

## Request Flow

1. User sends message.
2. Character loaded.
3. Scene context loaded.
4. Relevant memories and lorebook excerpts retrieved; active goals selected.
5. Prompt assembled, untrusted blocks wrapped.
6. Model generates reply.
7. Memory extraction runs in the background with its own DB session.
8. New memories stored.
