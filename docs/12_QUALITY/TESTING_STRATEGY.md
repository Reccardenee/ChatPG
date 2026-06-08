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

## CI
All tests run on PR. Coverage gate enforced.
