# ChatPG — AI Roleplay Engine

> **WIP — Work in Progress.** Under active development. APIs and data formats may change without notice.

Local-first AI roleplay framework for persistent characters with hierarchical memory,
multi-NPC conversations, and safety guardrails. Designed for solo TTRPG-style play and
creative writing with AI-powered NPCs.

New here? Start with the [Player's Guide](docs/USER_GUIDE.md) — a screenshot walkthrough
for people who just want to play. The [Windows test build](#windows-test-build) needs no
Python, Node.js or command line. For how the engine works internally — request path,
memory, prompt assembly, guardrails, voice, and the mechanisms borrowed from research
papers — read [How ChatPG works](docs/HOW_IT_WORKS.md).

## Features

- **Persistent characters**: name, race, class, alignment, personality, world scope, per-character guardrails and voice; import from JSON, YAML, Markdown or PDF sheets
- **Hierarchical memory**: episodic / semantic / procedural memories extracted in the background after each reply, deduplicated, scored by importance and retrieved by vector similarity
- **Scene management**: create, start, end, edit, delete; one active scene per character; add or remove participants
- **Multi-NPC conversations**: the addressed NPC answers (by name or explicit target), otherwise the last speaker; other NPCs' lines are attributed in the prompt
- **Guardrails**: intent classification (6 classes) with a strictness threshold, convincing-attempt evaluation, response validation with safe fallbacks, custom scope rules
- **DM commands**: `/act`, `/say`, `/narrate`, `/ooc`, `/retry`, `/scene set`, `/inject`, `/strictness`, `/character`, `/help`; all of them act on the real data
- **Lorebook**: per-character reference documents (TXT, Markdown, PDF), chunked and recalled as untrusted excerpts during chat
- **Goals**: persistent or scene-scoped, prioritised, optionally private goals that shape what an NPC notices and does
- **Streaming replies**: token streaming with stop, regenerate, copy and read-aloud; intent badges and the speaker-selection reason shown per turn
- **Local-first privacy**: everything lives in one SQLite file, with no telemetry or account; cloud providers are opt-in
- **Voice**: Piper text-to-speech with per-character voice and speed, Whisper speech-to-text from the browser microphone
- **Model-agnostic**: koboldcpp (default), Ollama, OpenAI and Anthropic, selectable globally or per message
- **React frontend**: dark mode, responsive layout, conversation history restored per character and scene

## Quick Start

```powershell
# One-command launcher (installs deps, starts backend + frontend, logs in .\logs)
.\scripts\start-chatpg.ps1

# Or with koboldcpp LLM server
.\scripts\start-chatpg.ps1 -KoboldCpp .\koboldcpp.exe -Model .\gemma-3-4b-it-Q4_K_M.gguf
```

The launcher uses `backend\.venv` when it exists.

## Scripted portfolio demo

From the repository root, use Python 3.12 and Node.js 22.12 or later. Run these
commands in PowerShell.

```powershell
py -3.12 -m venv backend/.venv
& backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
& backend/.venv/Scripts/python.exe scripts/portfolio-demo.py --open
```

The demo opens **The Broken Crown Inn**, an active scene with fictional characters,
prior dialogue and lore. Ask Aldric what he heard near the chapel to see the speaker
selection and reply. The demo uses scripted responses and a disposable database.
Use `--check` to verify a live turn through the app and then stop automatically.

## Windows test build

The build instructions below generate a portable ZIP. From an extracted ZIP,
Windows users can launch the app without installing Python or Node.js system-wide.

1. Extract the ZIP to a normal folder such as `C:\ChatPG` (not `Program Files`, not a
   OneDrive-synced folder).
2. Run **`START HERE.bat`** once. It installs a private Python runtime and the backend
   packages with [uv](https://docs.astral.sh/uv/), downloads a pinned koboldcpp build
   (v1.126.2, checksum verified) and the Qwen2.5 7B Instruct model (about 4.5 GB), and
   writes `backend\.env`. The app, the
   packages and the model stay inside the extracted folder; the Python runtime and caches
   go to `%APPDATA%\uv\python`, `%LOCALAPPDATA%\uv\cache` and
   `%USERPROFILE%\.cache\huggingface`. No admin rights and no services.
3. Run **`Start ChatPG.bat`** to play. It detects an NVIDIA GPU and offloads as many model
   layers as fit (falling back to the CPU), starts koboldcpp, starts the backend with the
   prebuilt frontend (`SERVE_FRONTEND=true`), and opens **http://127.0.0.1:8000**. Keep the
   console window open.
4. Run **`Stop ChatPG.bat`** (or close the console window) to stop.

Unsure about the hardware? Run **`Check My PC.bat`** first: it reports memory, free disk
and graphics card, gives a plain-language verdict and writes `pc-specs.txt`.

The ZIP contains `USER_GUIDE.html` and the `examples/` folder, plus a PDF guide when the
build can render it with Edge. The first
start downloads the embedding, speech-to-text and voice models on demand. To uninstall,
stop ChatPG and delete the folder (keep a copy of `backend\are.db` if you want your chats);
the uv and Hugging Face caches in your user profile can be deleted separately.

`SERVE_FRONTEND=true` makes the backend serve `frontend/dist` and exposes the API under
`/api`, so the packaged app needs one URL and no Node.js. Development is unchanged: Vite
on port 5173 proxies `/api` to the backend.

### Manual Start

```powershell
# Terminal 1 — Backend (port 8000)
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000 --reload

# Terminal 2 — Frontend (port 5173, proxies /api to the backend)
cd frontend
npm install
npm run dev

# Terminal 3 — LLM (optional)
.\koboldcpp.exe --model .\gemma-3-4b-it-Q4_K_M.gguf --port 5001
```

Open **http://127.0.0.1:5173** (or http://localhost:5173) in your browser.

## Configuration

Copy `backend/.env.example` to `backend/.env`. The main keys:

| Key | Default | Notes |
|-----|---------|-------|
| `LLM_PROVIDER` | `koboldcpp` | `koboldcpp`, `ollama`, `openai`, `anthropic` |
| `LLM_BASE_URL` / `LLM_MODEL` | empty | Override the provider's URL / model |
| `KOBOLDCPP_BASE_URL` | `http://localhost:5001` | |
| `OLLAMA_BASE_URL` / `OLLAMA_DEFAULT_MODEL` | `http://localhost:11434` / `gemma3:4b` | |
| `OPENAI_API_KEY` / `OPENAI_DEFAULT_MODEL` | empty / `gpt-4o` | Required for `openai` |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_DEFAULT_MODEL` | empty / `claude-haiku-5-5` | Required for `anthropic` |
| `CORS_ORIGINS` | localhost and 127.0.0.1 on 5173 | JSON list; only needed when not using the Vite proxy |
| `VOICE_MODEL_DIR` | `models/voice` | Relative to `backend/`; missing Piper voices are downloaded on first use |
| `SERVE_FRONTEND` / `FRONTEND_DIST` | `false` / `../frontend/dist` | Release builds only: serve the prebuilt SPA from the backend and expose the API under `/api` |

The frontend calls the backend through Vite's `/api` proxy. Set `BACKEND_URL` for a
different backend address, or `VITE_API_URL` to call the backend directly.

## Your data

Everything is local. Characters, scenes, messages, memories, goals and lorebook documents
live in `backend\are.db` (SQLite); relative paths resolve against `backend/` regardless of
the working directory. Logs go to `logs\`, voice models to `backend\models\voice\`, and the
embedding and speech-to-text models to your user cache.

There is no telemetry and no account. Local providers (koboldcpp, Ollama) keep every prompt
on your machine. Choosing OpenAI or Anthropic sends each turn's prompt to that provider
under their terms.

To back up, copy `backend\are.db` while ChatPG is stopped. To reset, stop ChatPG and delete
it; a fresh database is created on the next start. Deleting a character removes their
scenes, messages, memories, goals and documents.

## Examples

- [`examples/sample-character.json`](examples/sample-character.json) — importable character
  sheet (name, race, class, personality, speech style, goals)
- [`examples/sample-lorebook.md`](examples/sample-lorebook.md) — a setting document to add
  to a character's Lorebook

Import the character with **Characters → Import**, then create a scene and start chatting.
The [Player's Guide](docs/USER_GUIDE.md) walks through it with screenshots.

## Tests

```powershell
# Backend unit/integration tests (no network, no LLM needed)
cd backend
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\pytest -m "not slow"
# Tests against the real embedding model (downloads ~90 MB)
.venv\Scripts\pytest -m slow

# Frontend type check, build and E2E (E2E starts its own backend on port 8765
# with backend\e2e.db, so development data is never touched)
cd frontend
npm run typecheck
npm run build
npm run e2e:install
npm run test:e2e
```

Set `E2E_PYTHON` to the backend interpreter (e.g. `..\backend\.venv\Scripts\python.exe`) if `python` on PATH lacks the backend dependencies.

## Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.11+, FastAPI, SQLAlchemy |
| Database | SQLite |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) |
| Voice | Piper TTS, faster-whisper + Silero VAD |
| Frontend | React + TypeScript + Vite |
| UI Library | Tailwind v4 + shadcn/ui (Base UI) |
| State | TanStack Router + TanStack Query |
| LLM | koboldcpp (default), Ollama / OpenAI / Anthropic |

## Project Status

Milestone progress:
- M1 — Core engine (inference, character CRUD, working memory) ✓
- M2 — Memory persistence (scenes, messages, vector store) ✓
- M3 — Guardrails & multi-NPC ✓
- M4 — Voice (TTS/STT) ✓ (wired into the React chat)
- M5 — UI polish & memory tools ✓ (the legacy Streamlit UI has been removed)
- M6 — Player guide & Windows test build ✓ (portable ZIP, backend-served frontend)

Not yet:
- macOS and Linux packaging; those platforms run from source
- VTT integrations, the plugin SDK, and the Docker/Postgres/Qdrant deployment described
  in parts of `docs/` — those documents are design notes, not the live stack
- multi-user or networked play

## Building the Windows release

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build-release.ps1
```

This builds the frontend, regenerates `USER_GUIDE.html`/`.pdf` from
`docs/USER_GUIDE.md` (the PDF step uses the installed Microsoft Edge), and writes
`build\release\ChatPG-<version>-windows-test.zip`. The guide screenshots are captured by
`scripts\capture-user-guide.ps1`, which seeds `backend\demo.db` and runs an isolated demo
stack (stub LLM on 5099, backend on 8775, frontend on 5175).

## License

[MIT](LICENSE) for ChatPG source. [Third-party assets and notices](THIRD_PARTY.md) lists the separate upstream resources used by the app.
