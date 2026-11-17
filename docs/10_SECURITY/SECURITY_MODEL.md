# Security Model

## Local Mode
Nothing leaves the machine. No network access required.

## API Mode
Encrypted API keys. TLS for all connections.

## Secrets
Never stored in plain text. AES-256 at rest.

## Guardrails
The Guardrail Service enforces conversation scope. Intent classification and response validation run on the same model as the NPC — no additional data leaves the system. DMs can override, disable, or customize all guardrails per character.

A deterministic, model-free scan runs on every outbound classifier, convincing, reply, validator and extraction prompt, and on the NPC reply. It detects private keys, API keys, emails, phone numbers and per-character custom patterns, then redacts them or blocks the turn (`pii_action`). It runs even when roleplay guardrails are disabled. Violation logs record the category, rule name, scanner version, confidence and action, never the matched text. `fail_closed=True` blocks a reply when the response validator is unavailable; strictness 5 does the same.

## Key Principles
- No telemetry by default
- No external calls without explicit user consent
- All model provider calls are user-visible
