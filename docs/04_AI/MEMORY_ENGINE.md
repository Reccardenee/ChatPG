# Memory Engine

## Philosophy

NPCs should remember what matters and forget what does not.

## Memory Layers

### Working Memory
Recent messages. Budget pressure is handled at prompt assembly (see
`PROMPT_ENGINE.md`): pinned turns survive both capacity eviction and trimming,
and the oldest non-pinned turns are dropped first when a session exceeds
`PROMPT_MAX_TOKENS`.

### Long-Term Retrieval Gate
`VectorMemoryStore.retrieve_for_prompt` ranks memories with hybrid retrieval
(SQLite FTS5/BM25 + cosine, merged by reciprocal rank fusion) and classifies the
candidate set by **gate relevance**: `max(vector_score, lexical_coverage)`, where
`vector_score = 0.3 * importance + 0.7 * cosine` and lexical coverage is
IDF-weighted over the query's content terms and squared to punish partial
matches. With `MEMORY_HYBRID_ENABLED=false` the ranking is cosine-only and the
gate relevance is just the vector score.

- **good** — keep every candidate at or above `MEMORY_RELEVANCE_THRESHOLD`;
- **ambiguous** — keep the best 1–2 plus up to two recent session memories; if
  no candidate clears the threshold but the top-1 is distinctly ahead of the
  rest, keep that one leader as a weak match;
- **bad** — keep none; weak matches are not padded into the prompt;
- **degraded** — if neither an embedding nor a content-term match is available,
  keep the importance-ranked top-k rather than dropping every memory.

`MEMORY_TOP_K` bounds candidates, `MEMORY_RELEVANCE_THRESHOLD` drops weak
matches, and `MEMORY_GOOD_MARGIN` is the top-1-to-lowest-candidate margin below
which a set is ambiguous. `MEMORY_RRF_K`, `MEMORY_VECTOR_WEIGHT`,
`MEMORY_LEXICAL_WEIGHT` and `MEMORY_NAME_WEIGHT` tune the fusion; capitalized
query terms (proper names) get extra lexical weight. The defaults are calibrated
for `all-MiniLM-L6-v2` on `backend/evals/datasets/retrieval.json`; recalibrate
when changing the embedding model or score formula. Each chat turn logs the
policy, top-1, margin, count and kept memories.

The FTS5 index is an external-content table over `memories.summary` and
`memories.content`, kept current by insert/update/delete triggers created by
`ensure_schema()`. Lexical candidate selection still applies the same
current/`as_of` validity filters as vector retrieval. If the SQLite build has no
FTS5, the store falls back to Python lexical coverage ordering and logs a
warning. Retrieval is English-scoped: the tokenizer preserves accented and
non-Latin words, but stopwords, question words, and the eval sets are English.

### Long-Term Write Policy
Memory extraction is one JSON LLM call per exchange. Before the call, the
closest current memories are retrieved with `get_write_candidates`
(`MEMORY_CANDIDATE_K`, default 5) and included in the prompt. Unlike the prompt
gate, this candidate list does not drop weak matches: a contradiction can share
few words with the new exchange. The model returns one of:

- **ADD** — a new fact or event no candidate covers.
- **UPDATE** — a candidate is corrected, resolved, or replaced. The merged text
  becomes a new row; the old row is soft-closed with `valid_to` and
  `superseded_by`.
- **DELETE** — a candidate is explicitly retracted. The row is soft-closed with
  `valid_to` and no replacement. Rare, and a target id is required.
- **NOOP** — nothing worth storing, or the exchange only repeats a candidate.

UPDATE/DELETE targets must be in the candidate list. An invalid DELETE is
ignored. An UPDATE whose target id is not a current candidate (or was already
superseded) falls back to ADD so the extracted fact is not silently lost.
`find_duplicate` at `MEMORY_DEDUP_THRESHOLD` is only a last-resort guard against
a repeated ADD; it is not the write decision.

Reads default to current facts (`valid_to IS NULL`). `get_relevant`,
`get_relevant_scored` and `get_relevant_detailed` accept `as_of` to read the
facts valid at an earlier instant, including rows that were later superseded.
`get_relevant_detailed` also exposes the vector/lexical/RRF components for evals
and debugging. Superseded rows are kept, not hard-deleted, so a bad write is
recoverable. Each extracted row records the persisted assistant message id in
`source_message_id`; `source_document_id` is reserved for the later
document/lorebook corpus and stays NULL today.

Every memory is untrusted data in prompts. `Memory.source` records provenance
(`extraction`, `manual`, or `unknown` for legacy rows) and `Memory.trust`
defaults to `untrusted`; both are exposed by `MemoryEntry` and rendered in the
retrieved-memory block together with the memory id and, when present,
`source_document_id`. The P1-3 boundary in `app/services/untrusted.py` wraps
that block in `<<<UNTRUSTED ...>>>` delimiters and flags instruction-like text
instead of deleting it.

`database.ensure_schema()` runs at startup and adds `valid_from`, `valid_to`,
`superseded_by`, `source_message_id`, `source`, `trust` and
`source_document_id` to an existing `memories` table (idempotent, no Alembic);
it backfills `valid_from` from `created_at`, `source` to `unknown`, and `trust`
to `untrusted`, then creates or rebuilds the FTS5 index and triggers.
`backend/evals/datasets/contradictions.jsonl` exercises the write path with
scripted decisions; real model write quality still needs a generation provider.

### Scene Memory
Current encounter information.

### Campaign Memory
Long-term campaign events.

### Character Knowledge
Permanent facts.

## Memory Types

### Episodic
Events.

### Semantic
Facts.

### Social
Relationships.

### Emotional
Emotionally significant events.

## Memory Compression

Old memories are summarized into:
- campaign summaries
- relationship summaries
- faction summaries
