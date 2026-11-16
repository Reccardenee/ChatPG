# ChatPG / ARE research corpus

Generated: 2026-11-11T12:11:34+00:00

This corpus supports a paper-to-feature pass over the local-first ARE stack.
It is deliberately arXiv-centric for discovery, with Semantic Scholar used for
citation metadata and open-access links. Engineering sources are snapshotted
separately so repo/docs behavior can be checked against paper claims.

## What is here

| File | Purpose |
|---|---|
| `catalog.csv` | Flat, sortable catalog of selected papers and engineering sources |
| `catalog.jsonl` | Full records, including abstracts and selection metadata |
| `sources.bib` | BibTeX for all selected sources |
| `shortlist.md` | Top 30: 25 deep-read picks plus 5 alternates; deep picks link to notes |
| `notes/README.md` | Index of the 25 deep-read notes with verdicts, impact and effort |
| `synthesis.md` | Prioritized P0/P1/P2 fix/update/merge backlog and open decisions |
| `implementation-map.md` | Live symbols and gaps in the ARE code that the notes reference |
| `queries.yaml` | Track definitions, seed IDs, search queries and quotas |

PDFs, HTML snapshots, cloned metadata and logs live under the gitignored
`.research/` directory and are not committed.

## Counts

- Core papers: **100**
- Supplemental papers: **26**
- Total papers cataloged: **126**
- Deep-read picks: **25**
- Engineering sources: **27** (core 20, supplemental 7; blog: 3, docs: 3, repo: 21)

The supplemental wave keeps everything found in discovery rather than
replacing core picks. Supplemental sources are cataloged and snapshotted,
but they are not part of the 25 deep reads unless promoted later.

| Track | Core | Supplemental | Deep reads |
|---|---:|---:|---:|
| Memory architecture | 18/18 | 5/5 | 6/6 |
| Retrieval and RAG | 17/17 | 4/4 | 5/5 |
| Character and persona consistency | 15/15 | 4/4 | 4/4 |
| Multi-NPC orchestration | 12/12 | 4/4 | 3/3 |
| Guardrails and safety | 12/12 | 3/3 | 2/2 |
| Evaluation and benchmarks | 12/12 | 3/3 | 2/2 |
| Voice and speech | 7/7 | 2/2 | 2/2 |
| Runtime and inference | 7/7 | 1/1 | 1/1 |

## Selection method

1. Hand-curated seed IDs anchor each track to the canonical papers.
2. Three targeted arXiv queries per track add recent and adjacent work.
3. Semantic Scholar batch metadata supplies citation counts, venues, DOIs
   and open-access PDF links.
4. Duplicates are removed by arXiv ID, DOI and normalized title.
5. Seeds are selected first (up to the track quota), then search results are
   ranked by citation weight, keyword coverage, recency, code availability
   and seed status.
6. Deep reads use explicit curated picks per track, then the highest-scoring
   remaining selected papers fill the quota.
7. A supplemental wave reuses unselected candidates and extra queries without
   displacing anything from the core 100 + 20.

## Reproduce

Run from the repository root:

```powershell
backend\.venv\Scripts\python.exe scripts\research\collect.py all
backend\.venv\Scripts\python.exe scripts\research\collect.py validate
```

Use `--refresh` to bypass caches. Use `--limit N` with `download` to test
a few PDFs first. All network access uses the existing `httpx` dependency.

## Known limits

- Discovery is arXiv-first. ACL Anthology and OpenAlex are not queried in
  this pass, so a few non-arXiv venue-only papers may be missing.
- Citation counts are a popularity proxy, not a quality judgment; seeds and
  per-track keyword filters mitigate this. Semantic Scholar occasionally
  returns stale counts (for example, HELM), so treat them as approximate.
- Engineering snapshots are point-in-time copies. Re-run `engineering`
  before relying on stars, licenses or README claims.
- PDF availability reflects arXiv/open-access status at collection time.

## Next step

The 25 deep reads are written and indexed in `notes/README.md`; `shortlist.md`
links each deep-read pick to its note. The map from paper methods to live
service files is `implementation-map.md`, and the prioritized P0/P1/P2
fix/update/merge backlog is `synthesis.md`. The backlog is approved;
P0-1, P0-2 and P0-3 are implemented, and P0-4 is next.
Supplemental entries remain available as fallbacks and context.
