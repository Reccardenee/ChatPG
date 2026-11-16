# Deployment

## Local Mode (Default)

Everything runs on the user's machine. Use the one-command launcher:

```powershell
.\scripts\start-chatpg.ps1
```

This starts all components and health-polls them. See the script's `-SkipBackend`, `-SkipFrontend`, and `-SkipInstall` flags for partial starts.

### Stack
- **Frontend** — React + TypeScript + Vite (port 5173)
- **Backend** — FastAPI + uvicorn (port 8000)
- **Database** — SQLite (inline)
- **Embeddings** — sentence-transformers (all-MiniLM-L6-v2)
- **LLM** — koboldcpp (default, port 5001), with Ollama / OpenAI / Anthropic adapters

### Ports

| Service | Port |
|---------|------|
| Frontend (Vite) | 5173 |
| Backend (FastAPI) | 8000 |
| API Docs (Swagger) | 8000/docs |
| koboldcpp (optional) | 5001 |

## Manual Start

If the launcher script fails, start each component manually:

```powershell
# Terminal 1 — Backend
cd backend
python -m uvicorn app.main:app --port 8000 --reload

# Terminal 2 — Frontend
cd frontend
npx vite --port 5173 --host 127.0.0.1

# Terminal 3 — LLM (optional)
.\koboldcpp.exe --model .\models\Qwen2.5-7B-Instruct-Q4_K_M.gguf --port 5001
```

## API Mode (Future)

Backend runs as a service with remote model providers.

### Requirements
- Encrypted API key storage
- TLS for all connections
- Multi-tenant isolation
