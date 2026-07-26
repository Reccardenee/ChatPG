# OpenAI Integration

## Status
Implemented as an optional provider. Configure `OPENAI_API_KEY`, set
`LLM_PROVIDER=openai`, and optionally set `LLM_MODEL` / `LLM_BASE_URL`.

## Requirements
- API key configuration (never stored in plain text).
- Model selection (GPT-4o mini recommended for cost/quality).
- Streaming support.

## Abstraction

Implemented via the Provider abstraction layer.
