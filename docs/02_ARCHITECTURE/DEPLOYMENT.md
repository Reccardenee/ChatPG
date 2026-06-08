# Deployment

## Local Mode (Default)

Everything runs on the user's machine.

### Stack
- Frontend (TBD)
- FastAPI backend
- PostgreSQL
- Qdrant
- Ollama (optional, for local inference)
- Redis (for session state)

### Docker Compose Services
```
frontend
backend
postgres
qdrant
redis
ollama
```

## API Mode

Backend runs as a service with remote model providers.

### Requirements
- Encrypted API key storage
- TLS for all connections
- Multi-tenant isolation
