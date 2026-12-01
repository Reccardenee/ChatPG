# Model Providers

The backend talks to one provider per request through `app.providers.Provider`.
Providers are selected server-side; the browser may ask for a provider and model
but never supplies a base URL or API key.

## Providers

| Name | Type | Base URL setting | Default model |
|---|---|---|---|
| `koboldcpp` | local | `KOBOLDCPP_BASE_URL` (default `http://localhost:5001`) | server-defined |
| `ollama` | local | `OLLAMA_BASE_URL` (default `http://localhost:11434`) | `OLLAMA_DEFAULT_MODEL` (`gemma3:4b`) |
| `openai` | hosted | `OPENAI_BASE_URL` (default `https://api.openai.com/v1`) | `OPENAI_DEFAULT_MODEL` (`gpt-4o`) |
| `anthropic` | hosted | fixed SDK endpoint | `ANTHROPIC_DEFAULT_MODEL` |

## Configuration

Settings are read from environment variables or the gitignored
`backend/.env`. Common settings:

| Variable | Meaning |
|---|---|
| `LLM_PROVIDER` | default provider name (`koboldcpp`) |
| `LLM_MODEL` | default model override |
| `LLM_BASE_URL` | provider override used by `koboldcpp`/`ollama` and passed through when configured |
| `LLM_MAX_TOKENS`, `LLM_TEMPERATURE`, `LLM_TIMEOUT` | generation limits |
| `LLM_RETRIES`, `LLM_RETRY_BACKOFF` | transient-error retries (connection, timeout, 429/5xx) |
| `LLM_FALLBACK_PROVIDERS` | explicit comma-separated fallback chain; empty disables fallback |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | hosted provider credentials |

Never commit `backend/.env` or any key. A missing key is a provider-configuration
error (HTTP 503), not a silent fallback.

## Per-request selection

`POST /chat` and `/chat/stream` accept `provider` and `model`. `model` is
forwarded to the selected provider. `base_url` is deliberately not accepted from
the client. An unknown provider is a 400; a provider that is configured but
unreachable is a 503.

## Fallback policy

- Fallback is off by default.
- Set `LLM_FALLBACK_PROVIDERS=ollama,openai` to opt in. Order is preserved and
  duplicates or the primary provider are skipped.
- Fallback is skipped when the request names a `provider` or `model`: an explicit
  choice fails loudly instead of silently switching backends.
- Only transient provider failures fall back. Validation errors and bad requests
  do not switch providers.
- Every answer reports `provider`, `model` and `fallback_used`, so the client can
  show which backend actually replied.
- Provider retries (`LLM_RETRIES`) happen inside each provider before the chain
  moves to the next one.

## Health and listing

- `GET /providers` lists provider names and marks the configured default.
- `GET /health/llm` checks the default or a named provider and reports whether it
  is reachable.
