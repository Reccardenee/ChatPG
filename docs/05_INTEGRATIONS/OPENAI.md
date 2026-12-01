# OpenAI Integration

## Status

Implemented as an optional hosted provider. Configure `OPENAI_API_KEY`, set
`LLM_PROVIDER=openai`, and optionally set `OPENAI_DEFAULT_MODEL` or `LLM_MODEL`.
The key lives only in the gitignored `backend/.env` or the process environment.

## Requirements

- API key configuration; a missing key returns HTTP 503.
- Model selection per request through the `model` field or a server default.
- Streaming support.
- Transient retries and opt-in fallback; see `docs/07_BACKEND/PROVIDERS.md`.

## Abstraction

Implemented through the `Provider` interface in `backend/app/providers/`, with
the OpenAI SDK imported lazily so an install without it only breaks this
provider.
