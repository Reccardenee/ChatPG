# ChatPG — AI Roleplay Engine

> **WIP — Work in Progress.** Under active development. APIs and data formats may change without notice.

Local-first AI roleplay framework for persistent characters with hierarchical memory,
multi-NPC conversations, and safety guardrails. Designed for solo TTRPG-style play and
creative writing with AI-powered NPCs.

## Features

- **Persistent characters** — name, race, class, alignment, personality profiles
- **Hierarchical memory** — episodic / semantic / procedural memory with importance scoring and vector retrieval
- **Scene management** — full lifecycle (create → start → end), multi-character scenes
- **Multi-NPC conversations** — agent router detects name mentions, targets specific NPCs, falls back to last speaker
- **Guardrails** — intent classification (6 classes), DM commands (10 commands), response validation with safe fallbacks
- **Message persistence** — conversations survive restarts (SQLite)
- **Model-agnostic** — local inference via koboldcpp, optional OpenAI / Anthropic providers
- **Streamlit frontend** — dark theme, custom CSS, chat bubbles, memory editor, guardrails editor

## Quick Start

```bash
# Clone and set up
git clone <repo-url>
cd ChatPG

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install dependencies
pip install -r backend/requirements.txt

# Start backend
cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Start frontend (in another terminal)
cd backend/frontend
streamlit run app.py --server.port 8501
```

Requires an LLM backend (koboldcpp recommended) running on `localhost:5001`.

## Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.13, FastAPI |
| Database | SQLite |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) |
| Frontend | Streamlit |
| LLM | koboldcpp (default), OpenAI / Anthropic (optional) |

## Project Status

Active development. Milestone progress:
- M1 — Core engine (inference, character CRUD, working memory) ✓
- M2 — Memory persistence (scenes, messages, vector store) ✓
- M3 — Guardrails & multi-NPC ✓
- M4 — Voice (TTS/STT) — planned
- M5 — UI polish & memory tools ✓

## License

MIT
