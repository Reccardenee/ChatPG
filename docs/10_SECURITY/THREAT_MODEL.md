# Threat Model

## Status
To be completed.

## Known Threats
- API key leakage (mitigated by encrypted storage)
- Prompt injection via character sheets (mitigated by the P1-3 untrusted-content boundary: delimited, labelled blocks and visible flags; not a hard guarantee)
- Unauthorized model provider access (mitigated by user authentication)
