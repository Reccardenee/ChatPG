# Security Model

## Local Mode
Nothing leaves the machine. No network access required.

## API Mode
Encrypted API keys. TLS for all connections.

## Secrets
Never stored in plain text. AES-256 at rest.

## Guardrails
The Guardrail Service enforces conversation scope. Intent classification and response validation run on the same model as the NPC — no additional data leaves the system. DMs can override, disable, or customize all guardrails per character.

## Key Principles
- No telemetry by default
- No external calls without explicit user consent
- All model provider calls are user-visible
