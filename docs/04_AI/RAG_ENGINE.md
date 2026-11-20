# RAG Engine

## Retrieval Pipeline

1. Retrieve character facts from `memories`.
2. Retrieve character-owned document chunks from `document_chunks`.
3. Rank each corpus by relevance; apply the memory gate separately.
4. Assemble context: memories keep their calibrated block, lorebook excerpts get
   their own block with document title, locator, and chunk provenance.
5. Trim by prompt budget: history, then lore, then memories, then scene.

## Lorebook Retrieval

Documents are ingested as overlapping character chunks (PDF chunks are page
scoped). Retrieval is query-driven and character-scoped: no query returns no
lore, and chunks below `DOCUMENT_RELEVANCE_THRESHOLD` are dropped. At most
`DOCUMENT_TOP_K` chunks are kept, with a per-document cap.

The lorebook block is wrapped as untrusted data and capped by
`DOCUMENT_MAX_TOKENS`. See `../03_DATA/LOREBOOK.md` for the full pipeline and API.

## Importance Scoring

Factors:
- recency
- emotional impact
- relationship impact
- plot relevance
