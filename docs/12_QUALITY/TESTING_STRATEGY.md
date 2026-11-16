# Testing Strategy

## Unit Tests
Coverage target: > 80%.

## Integration Tests
- Database operations
- Vector search
- Model provider connections

## AI Tests
- Persona consistency tests (NPC responds in-character across variations)
- Memory retrieval tests (correct memories returned for given context)
- Hallucination tests (NPC doesn't invent facts not in its knowledge base)

## Offline evals
The AI checks above use the offline harness in `backend/evals/` (run from
`backend/`; see its README):

```powershell
.venv\Scripts\python.exe -m evals validate
.venv\Scripts\python.exe -m evals run retrieval
.venv\Scripts\python.exe -m evals run contradictions
.venv\Scripts\python.exe -m evals run roleplay --provider ollama --model <model>
```

The harness is intentionally not part of the default pytest job; it needs a
local generation model for the roleplay suite. The contradiction suite uses
scripted extraction decisions, so it checks the write/validity path without a
model. Pure pieces (metrics, dataset validation, judge order-swap logic, memory
write policy, lexical scoring, FTS5/BM25-vs-vector fusion) are unit-tested in
`backend/tests/test_evals.py`, `backend/tests/test_vector_memory.py`,
`backend/tests/test_lexical.py` and `backend/tests/test_extraction.py`.
It is not wired into CI yet.

## CI
All tests run on PR. Coverage gate enforced.
