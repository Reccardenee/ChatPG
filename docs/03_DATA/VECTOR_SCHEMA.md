# Vector Schema

There is no external vector database. Embeddings live on ordinary SQLite rows as
JSON text and are loaded, ranked and scored in Python. The model is
`sentence-transformers/all-MiniLM-L6-v2` (384-dimensional, normalized, so dot
product equals cosine).

## Table: memories

| Field        | Type      | Notes |
| ------------ | --------- | ----- |
| id           | UUID      | primary key |
| character_id | UUID      | retrieval scope |
| scene_id     | UUID/null | originating scene, if any |
| memory_type  | TEXT      | `episodic`, `semantic`, `procedural` |
| embedding    | TEXT      | JSON float array, 384d, or null when embeddings are unavailable |
| importance   | FLOAT     | 0.0–1.0, part of the ranking score |
| summary      | TEXT      | prompt-visible fact |
| content      | TEXT      | optional detail, not sent to chat |
| source, trust | TEXT     | provenance (`extraction`, `manual`, `unknown`; `untrusted`) |
| secret       | BOOLEAN   | owner sees it as `[private]` in the prompt |
| valid_from, valid_to, superseded_by | mixed | soft-close validity metadata |

## Table: document_chunks

| Field       | Type | Notes |
| ----------- | ---- | ----- |
| id          | UUID | primary key |
| document_id | UUID | parent document |
| character_id | UUID | retrieval scope |
| chunk_index | INTEGER | ordering within the document |
| locator     | TEXT | character or page offsets |
| text        | TEXT | excerpt text |
| embedding   | TEXT | JSON float array, 384d, or null |

## Retrieval

Memory retrieval combines:

- cosine similarity on the stored embedding;
- FTS5/BM25 lexical candidates merged by reciprocal rank fusion
  (`MEMORY_HYBRID_ENABLED=true` by default);
- an importance weight and a gate that drops weak or ambiguous matches;
- character scoping and `valid_to IS NULL` (current facts by default).

Lorebook retrieval separately scores chunks by `max(cosine, lexical coverage)`.
There is no recency decay, no ANN index and no metadata prefilter beyond SQL
predicates on `character_id` and validity.
