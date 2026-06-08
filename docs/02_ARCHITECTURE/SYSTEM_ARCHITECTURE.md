# System Architecture

## Overview

Frontend -> Orchestrator -> Memory + Model Providers

### Frontend
- To be decided

### Backend
- FastAPI
- Python

### Storage
- PostgreSQL
- Qdrant (or similar)

### Model Providers
- Ollama
- LM Studio
- OpenAI-compatible APIs
- Anthropic-compatible APIs

## Request Flow

1. User sends message.
2. Character loaded.
3. Scene context loaded.
4. Relevant memories retrieved.
5. Prompt assembled.
6. Model generates reply.
7. Memory extraction runs.
8. New memories stored.
