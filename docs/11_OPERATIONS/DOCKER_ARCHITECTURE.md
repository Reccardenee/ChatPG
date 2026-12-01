# Deployment Architecture

## Status

There is no Docker or Compose file in the repository. ARE runs directly on the
host with two processes:

```
Browser
  ↓
Vite dev server (5174) or built static assets
  ↓ /api proxy
FastAPI (8000)
  ↓
SQLite (backend/are.db)
  ↓
Local model server when configured (koboldcpp :5001 or Ollama :11434)
```

## Local services

| Service | Required | Notes |
|---|---|---|
| FastAPI backend | yes | `uvicorn app.main:app --port 8000` from `backend/` |
| Frontend | yes | `npm run dev` from `frontend/` |
| SQLite | yes | default file `backend/are.db` |
| koboldcpp | default provider | expected at `http://127.0.0.1:5001` |
| Ollama | optional | local alternative |
| Hosted provider | optional | OpenAI or Anthropic API key in gitignored `backend/.env` |

The launcher `scripts/start-chatpg.ps1` starts the backend and frontend
together. On this machine use:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-chatpg.ps1
```

## E2E isolation

Playwright starts its own backend on port `8765` with `backend/e2e.db` and its
own frontend on `5174`. Never point tests at `backend/are.db`, and stop stale
servers on those ports before trusting a run.

## Non-goals

No Postgres, Qdrant, Redis or container orchestration is implemented. Adding a
vector database or Redis is deferred until measurements justify it.
