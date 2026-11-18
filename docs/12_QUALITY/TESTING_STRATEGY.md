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
.venv\Scripts\python.exe -m evals run classifier --provider ollama --model <model>
.venv\Scripts\python.exe -m evals run roleplay --provider ollama --model <model>
.venv\Scripts\python.exe -m evals run voice --manifest ..\.research\voice\manifest.jsonl
```

The voice suite is deterministic (Whisper on CPU) but needs a local audio
manifest and cached model; it is still excluded from the default pytest job.
LibriSpeech dev-clean is a public read-speech proxy because the repository has no
human roleplay recordings; it is not acceptance evidence for fantasy proper
nouns.

The harness is intentionally not part of the default pytest job; it needs a
local generation model for the classifier and roleplay suites. The
contradiction suite uses scripted extraction decisions, so it checks the
write/validity path without a model. The classifier suite reports both accuracy
and the schema-constrained call's retries/final failures; zero final JSON
failures is the P1-2 acceptance gate. Pure pieces (metrics, dataset validation,
judge order-swap logic, memory write policy, lexical scoring,
FTS5/BM25-vs-vector fusion, JSON schema emission/retry) are unit-tested in
`backend/tests/test_evals.py`, `backend/tests/test_vector_memory.py`,
`backend/tests/test_lexical.py`, `backend/tests/test_llm_json.py` and
`backend/tests/test_extraction.py`.
It is not wired into CI yet.

## Guardrail policy tests
`backend/tests/test_guardrails.py` covers the P1-4 policy without a model:
category validation and defaults, email/phone/API-key detection and redaction,
custom patterns, classifier, convincing and extraction-prompt redaction, input
and output blocking, validator fail-closed behaviour, the output-category
allowlist, and category/version/confidence violation logs. A PII canary must
never appear in a provider prompt or a persisted reply.

## Multi-NPC control tests
`backend/tests/test_speaker_selector.py` covers each deterministic score
component (target, name, last speaker, silence, relationship, topic), the
fallback order and the selection log. `backend/tests/test_scene_beat.py` covers
question/scene-change/max-turn termination, a shared two-NPC beat, `/scene`
termination, the reported speaker reason and the persona goal directive. No
model is needed.

## Persona prompt tests
`backend/tests/test_persona.py` covers the P1-1 labelled rendering (identity,
traits, values, goal, speech style, avoid list), the knowledge-boundary split
from `scope.knows`/`scope.does_not_know`, the five-example cap and style-only
marker, preservation of unknown personality keys, the goal fallback, optional
fields surviving JSON import, and the untrusted-sheet boundary in the assembled
prompt. No model is needed; the live comparison is the roleplay eval.

## Voice STT tests
`backend/tests/test_stt.py` covers detailed segments and confidence flags,
VAD rejection versus a bad transcript, short-span rejection, initial-prompt
forwarding, the text-only compatibility path, `/stt` metadata and character
context, prompt deduplication/limits and sentence-start filtering.
`backend/tests/test_voice_eval.py` covers word error rate counts, name recovery,
manifest validation and the prompt-on/off runner using a fake STT service. The
live WER run is `python -m evals run voice`; its corpus is external and
gitignored.

## CI
No CI workflow currently runs these gates.
