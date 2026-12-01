# Observability

## Status

No metrics backend, tracing or JSON log pipeline is implemented. Diagnostics come
from Python logging and the HTTP responses.

## What exists

- Uvicorn access logs and application logs on stdout.
- Memory retrieval logs the assessed relevance policy and applied writes.
- Guardrail violation logs carry category, version, confidence, action and rule
  name, but never the matched text.
- Prompt sanitization logs when untrusted content looks instruction-like.
- Chat responses report `provider`, `model`, `fallback_used` and token `usage`.
- Voice benchmark reports live under `.research/evals/` (not committed data).

## Not implemented

- Structured/JSON logging or log shipping
- Distributed tracing
- Metrics endpoints, dashboards or alerting
- Model-inference latency histograms
- Per-session cost accounting beyond the token usage in the response

Evaluate a lightweight metrics layer only if local debugging or evals show a
need; do not add a hosted observability dependency by default.
