# Synthesis: paper-to-backlog for ChatPG / ARE

Status: **approved; P0-1–P0-4 and P1-1 through P1-7 implemented, with P1-6
proxy-validated only — roleplay-speech acceptance is unavailable because no
human roleplay/fantasy recordings exist**. Live baselines are measured
on a local KoboldCpp server with Qwen 2.5 7B Instruct (Q4_K_M). It replaced Gemma
3 4B after better write-decision and judge-calibration results. Extraction summary
quality, not the write machinery, is the remaining limit. Request-path changes so
far: a read-only `get_relevant_scored()` helper, a calibrated retrieval gate in
`vector_memory.py`/`build_prompt_stack`, budgeted late memory placement in
`build_prompt_stack`, candidate-driven ADD/UPDATE/DELETE/NOOP memory writes with
soft-close validity metadata, and the untrusted-content boundary for sheets,
scenes, memories, imports and extraction input.

Inputs: 25 deep-read notes (`docs/research/notes/`), 100 core + 26 supplemental
papers, 27 engineering sources, and the live-code map in
`docs/research/implementation-map.md`. Every item below cites the note(s) it comes
from; the notes cite the paper tables.

## Executive summary

The corpus does **not** call for an architecture rewrite. ARE already has the
right shape: a retriever, a prompt stack, a guardrail pass, a speaker selector,
and a provider abstraction. At the start of this pass it lacked:

1. **Measurement.** There is no offline eval, no retrieval metric, and no
   regression comparison. Every other change is therefore unfalsifiable.
2. **Attention-aware prompt assembly.** Retrieved memories are injected early and
   unconditionally, in a prompt whose important content is at the end.
3. **Retrieval quality control.** `get_relevant` always returns five memories
   with no confidence, threshold, fallback, or lexical signal.
4. **Memory write correctness.** Extraction appends facts; it does not decide
   whether a new fact updates, contradicts, or duplicates an old one.

The four P0 workstreams address exactly those. All four are now implemented; the
cheapest single win was moving the memory block next to the current user turn,
and the highest-leverage investment is the eval harness that makes the rest
measurable.

Verdict distribution across the 25 deep reads: **21 adapt, 4 monitor, 0 adopt,
0 reject**. The monitors are GraphRAG (`2404.16130`), RoleLLM (`2310.00746`),
A-MEM (`2502.12110`), and Moshi (`2410.00037`) — each has a useful idea but a
cost or transfer problem that rules out adoption now. No paper justified a new
runtime dependency.

Action vocabulary used below: **Fix** = correct existing behavior; **Update** =
extend or replace an existing component; **Merge** = consolidate duplicate code
or fold a method into an existing path; **Add** = new capability.

## How items were prioritized

- **P0** = a prerequisite for judging other work, or a cheap change with strong,
  directly transferable evidence. Ship in this order.
- **P1** = next; valuable and well-supported, but depends on P0 measurement or
  touches a wider surface.
- **P2** = later, speculative, large, or monitor-only. Revisit after P0/P1 data.
- Items were de-duplicated across notes. Where several papers pointed at the same
  change (e.g. memory position, relevance gating), the item cites all of them.
- Effort is relative to this codebase: **small** ≈ 1–2 days, **medium** ≈ 3–5
  days, **large** ≈ 1–2 weeks or a schema/UX change.

---

## P0 — start here

### P0-1. Measurement foundation: retrieval metrics, roleplay rubric, judge harness

**Action:** Add. **Effort:** medium. **Confidence:** high.
**Status:** implemented 2026-11-12 (see “Implemented” below).

Build `backend/evals/` as an offline package (not imported by the app, not run in
the default pytest job) containing:

- **Retrieval golden set.** 30–50 stored memories across 3–5 characters and 20
  queries, each labeled with the memory IDs that should be retrieved. Metrics:
  `recall@5`, `MRR`, `nDCG@5`. Deterministic and free.
- **Roleplay golden set.** 20–30 turns across 3–5 characters, including a
  knowledge question answerable from memory, a question whose answer is *not*
  stored, a style-sensitive turn, and a continuity/contradiction case. Rubric:
  attribute consistency, behavior consistency, knowledge accuracy, engagement
  (1–5, anchored).
- **Judge runner.** Pairwise and single-answer modes; every pairwise comparison
  runs in both orders and disagreement becomes a tie. Record character count,
  sentence count, and dialogue/action ratio with every verdict. Pin provider,
  model, prompt-template hash, and temperature in the output.
- **Reports.** Separate retrieval and generation sections; JSON plus a short
  Markdown summary. No composite score that hides which stage regressed.

**Where:** new `backend/evals/` (`runner.py`, `metrics.py`, `judge.py`,
`dataset.py`, `store.py`, `report.py`, `analysis.py`, `providers.py`,
`embeddings.py`, `cli.py`, `datasets/*.jsonl`). The harness calls
`VectorMemoryStore.get_relevant_scored` and `inference.chat_with_character`
directly; its own 64-dim fake embeddings are used only for the no-download
smoke test.

**Evidence:**
- Ragas: faithfulness/answer-relevance/context-relevance agree with humans at
  0.95 / 0.78 / 0.70, and stage separation is the point; context relevance is the
  weakest metric, which is why retrieval gets a labeled deterministic metric
  instead (note `2309.15217`).
- LLM-as-judge: GPT-4 reaches 85% agreement with humans vs 81% human-human, but
  only 65% order-consistency on near-ties, and a repetitive-list attack fools
  Claude/GPT-3.5 91.3% of the time vs GPT-4 8.7%. Order swapping and length
  logging are mandatory (note `2306.05685`).
- LongMemEval: key expansion raises GPT-4o recall@5 from 0.582 to 0.732 and QA
  top-5 from 0.615 to 0.714 — retrieval improvements are measurable and worth
  measuring (note `2410.10813`).

**Acceptance (met):** `python -m evals validate` passes; `python -m evals run
retrieval` prints a baseline recall@5/MRR; `python -m evals run roleplay` is
wired to the production chat path. Generation determinism is best-effort:
temperature is fixed at 0.0, but providers may still vary. The only request-path
change is the read-only `get_relevant_scored()` refactor.

**Implemented:**

- `backend/evals/` package with `dataset.py`, `metrics.py`, `store.py`,
  `report.py`, `judge.py`, `analysis.py`, `embeddings.py`, `providers.py`,
  `runner.py`, `cli.py` and `README.md`.
- `datasets/retrieval.json`: 4 characters, 40 memories, 25 labeled queries
  (including five paraphrase queries), 2 negative queries with no correct
  memory.
- `datasets/roleplay.jsonl`: 26 synthetic cases, at least 5 per category
  (memory, unknown, style, continuity, engagement), across the same 4 characters.
- `datasets/roleplay_pairs.jsonl`: 30 A/B pairs with human labels
  (14 A, 12 B, 4 tie), including two length-bias traps.
- `backend/tests/test_evals.py`: 16 unit tests for metrics, dataset validation,
  order-swap handling, rubric parsing and the fixed-temperature wrapper. The eval
  suite itself is not run by pytest.
- Retrieval baseline (real `all-MiniLM-L6-v2` embeddings, 2026-11-12):
  **Recall@5 0.960, MRR 0.960, nDCG@5 0.960**; negative-query top-1 scores
  0.433 and 0.436. The one miss is a paraphrase (“What did your mother leave
  you?” does not retrieve the silver-compass memory). This is a regression floor,
  not a production-quality claim.
- Live roleplay baseline (KoboldCpp, Qwen 2.5 7B Instruct Q4_K_M, 2026-11-14):
  deterministic checks **8/14**; retrieval policies good 9 / ambiguous 2 / bad 15;
  self-judged rubric means consistency 3.58, knowledge 3.92, engagement 3.42,
  style 3.42; 0 judge parse failures. The rubric is self-judged, so deterministic
  checks and judge calibration are the meaningful signals.
- Live judge calibration (same model): order consistency **0.900**, agreement with
  the 30 human labels **0.900** (non-tie 0.962), judge tie rate 0.100, prefers
  longer 0.815. The previous Gemma 3 4B judge scored 0.800 / 0.833 / 0.846 and
  was retired; a different local judge is still worth measuring.

**Why P0:** every later item claims an improvement. Without this, none can be
verified, and prompt changes will be argued instead of tested.

---

### P0-2. Prompt assembly: put memories where the model attends, and bound the prompt

**Action:** Fix + Update. **Effort:** small–medium. **Confidence:** high.
**Status:** implemented 2026-11-12 (see “Implemented” below).

Two coupled changes in `build_prompt_stack`:

1. **Position.** Move the retrieved-memory block from an early system message to
   immediately before the latest user turn, after scene context and history.
   Label it explicitly: `Retrieved memories (background, not spoken):`. Keep
   directives after it so the final instruction is still a directive. Test both
   a late system message and a late user-role block, because providers differ in
   how they treat system content.
2. **Budget.** Add `prompt_max_tokens` and `memory_max_tokens` to `Settings`.
   Start with a character/4 estimate, then swap in a real tokenizer (P2). Trim
   in this order: oldest non-pinned history, lowest-scored memory, verbose scene
   description. Never silently drop the persona or the current user turn.

Also update `WorkingMemory` (currently `deque(maxlen=20)` with no pressure
signal) to evict into a summary or a pinned-fact list when the prompt budget is
exceeded, rather than only when the deque is full.

**Where:** `backend/app/services/inference.py` (`build_prompt_stack`,
`_history_for`), `backend/app/services/memory.py` (`WorkingMemory`),
`backend/app/config.py` (`Settings`), `backend/tests/test_inference.py`.

**Evidence:**
- Lost in the Middle: accuracy is U-shaped by position; GPT-3.5-Turbo's
  worst-case 20/30-document score falls below its closed-book 56.1% despite
  88.3% oracle accuracy. Extended context does not fix it; query-aware
  contextualization gains only ~1.5% (note `2307.03172`).
- MemGPT: a fixed context window needs an explicit budget and eviction policy,
  not an ever-growing transcript (note `2310.08560`).
- Generative Agents: recency and importance both matter for what to retrieve and
  what to keep in the prompt (note `2304.03442`).

**Acceptance:** a `FakeProvider` test asserts the exact block order and that the
memory block precedes the final user turn; a long-session test stays under
`prompt_max_tokens`; the roleplay eval shows no regression.

**Risks:** system-role handling differs across koboldcpp/Ollama/OpenAI/Anthropic;
gate the position change behind a setting and compare on the eval set. A late
memory block can be read as conversation, so the label matters.

**Implemented (2026-11-12):**

- `build_prompt_stack` places the memory block immediately before the current
  user turn by default (`PROMPT_MEMORY_POSITION=late`), labelled
  `Retrieved memories (background, not spoken):`. `early` restores the old
  placement after the persona; `PROMPT_MEMORY_ROLE=user` sends the block as
  user content. Directives remain the final system message.
- `Settings` adds `prompt_max_tokens=4096`, `memory_max_tokens=512`,
  `prompt_memory_position` (`early|late`) and `prompt_memory_role`
  (`system|user`). All are documented in `backend/.env.example`.
- `app/services/prompt_budget.py` provides the deterministic character/4
  estimate. `build_prompt_stack` caps the memory block, then trims oldest
  non-pinned history, lowest-scored memory and verbose scene description in that
  order. Persona, the current user turn and directives are never trimmed; a
  budget too small for them logs a warning instead of silently dropping them.
- `WorkingMemory` messages accept `pinned=True`. Pinning survives both the
  20-message capacity cap and prompt-budget trimming, and is runtime-only (not
  persisted). Summary-based eviction is not implemented: a useful summary needs
  a model call and belongs with the extraction/write-policy work (P0-4); pinning
  is the deterministic first step.
- `backend/tests/test_inference.py` adds nine tests: late and early placement,
  system and user memory roles, directive order, long-session budget, pinned
  history, memory cap, the persona/current-user guarantee, and scene-description
  trimming.
- Roleplay reports record the prompt budget and placement, so early-vs-late runs
  are comparable. The live regression baseline (Qwen 2.5 7B) is recorded in
  `backend/evals/README.md`.

**Acceptance (met):** block order and the budget bound are covered by tests; the
roleplay eval baseline exists and is model-specific rather than a CI gate.

---

### P0-3. Retrieval quality gate and local fallback

**Action:** Fix + Add. **Effort:** small. **Confidence:** high.
**Status:** implemented 2026-11-13 (see “Implemented” below).

`get_relevant` currently scores `0.3 * importance + 0.7 * cosine` and returns
`limit=5` unconditionally. Add a quality assessment and a policy:

- Compute `top1` score, `top1 - top5` margin, and the count above a configurable
  threshold.
- Classify the set as **good**, **ambiguous**, or **bad**.
- Policy: good → inject the best memories; ambiguous → best 1–2 plus recent
  session memories; bad → no long-term memories, optionally a short "nothing
  relevant recalled" marker. Never call a web search from the chat path.
- Drop memories below the threshold instead of padding to five.
- Move `limit=5` into `Settings.memory_top_k`.
- Log `{message_id, top1, margin, count, policy}` per turn.

**Where:** `backend/app/services/vector_memory.py` (`get_relevant`,
`find_duplicate`), `backend/app/services/inference.py`
(`build_prompt_stack`), `backend/app/routers/api.py` (`_prepare_chat`) for the
log record, `backend/app/config.py`.

**Evidence:**
- CRAG: a three-way retrieval verdict plus fallback lifts LLaMA2 PopQA 50.5→54.9
  and Bio 44.9→47.7; on top of Self-RAG it lifts PopQA 52.8→59.8 and PubHealth
  39.0→75.6. The transferable part is the decision and the fallback, not the
  trained evaluator or web search (note `2401.15884`).
- Self-RAG: indiscriminate retrieval "diminishes LM versatility"; retrieve on
  demand, filter by relevance, check support (note `2310.11511`).
- RAG: the best `k` depends on reader and task; ARE has no evidence for 5
  (note `2005.11401`).

**Acceptance:** an unrelated query against a populated store injects zero
long-term memories and follows the bad path; a partially relevant query follows
the ambiguous path; the log line exists for every chat turn.

**Risks:** a threshold tuned for `all-MiniLM-L6-v2` may not transfer; a too
aggressive gate makes characters forgetful. Calibrate on the P0-1 golden set.

**Implemented (2026-11-13):**

- `vector_memory.assess_retrieval` computes `top1`, the `top1` to lowest-candidate
  margin, and the count at or above the threshold. It returns `good`,
  `ambiguous`, `bad`, or `degraded`.
- `vector_memory.retrieve_for_prompt` applies the policy: good keeps every
  candidate above the threshold; ambiguous keeps the best 1–2 plus up to two
  recent session memories (deduplicated); bad keeps none, with no "nothing
  recalled" marker (silence is less likely to make the model deny knowledge it
  has in the persona); degraded keeps the importance-ranked top-k when the query
  cannot be embedded. A set with no candidate above the threshold but a
  distinctly leading top-1 (multiple candidates, margin at least
  `memory_good_margin`) is ambiguous and keeps that one leader. This recovers
  the roleplay continuity case "left hand" vs the stored "right palm" (top-1
  0.397, margin 0.123) without admitting the two negative queries (margins
  0.035/0.086), which have no distinct leader.
- Weak candidates are dropped instead of padding to five. `memory_top_k`,
  `memory_relevance_threshold` and `memory_good_margin` are in `Settings` and
  documented in `backend/.env.example`.
- `build_prompt_stack` logs one info line per turn:
  `policy`, `top1`, `margin`, `count`, `kept`, `semantic`, character and session.
  Chat requests have no message id, so `session_id` identifies the turn.
- Defaults are calibrated on `retrieval.json` with the production embedding
  model: 25/25 positive queries pass the threshold (lowest top-1 0.442), both
  negative queries are `bad` (0.433/0.436), and the two near-tie positives
  (margins 0.099/0.111) use the ambiguous policy. The retrieval report now shows
  the gate table and per-query policy; roleplay reports show the policy per case
  and judge only the gated memories.
- `backend/tests/test_vector_memory.py` covers the four verdicts and the
  lone-candidate margin. `backend/tests/test_inference.py` covers an unrelated
  query producing no memory block, a near-tie query using ambiguous plus recent
  session context, and the per-turn log line.

**Acceptance (met):** the unrelated query injects zero long-term memories and
logs `policy=bad`; the near-tie query logs `policy=ambiguous` and includes the
recent session memory; every chat turn with a DB session logs one retrieval line.
The live roleplay baseline (Qwen 2.5 7B) logged good 9 / ambiguous 2 / bad 15 and
passed 8/14 deterministic checks; its rubric scores are self-judged and are not
used as a hard gate.

---

### P0-4. Memory write policy: decide ADD / UPDATE / DELETE / NOOP

**Action:** Update + Merge. **Effort:** medium. **Confidence:** high.
**Status:** implemented 2026-11-14 (see “Implemented” below).

Extraction currently writes new memories and `find_duplicate` prevents exact
near-duplicates at a 0.9 threshold, but there is no update/contradiction path. A
character can hold "the player owes 50 gold" and "the player paid the debt" at
the same time.

Fold an explicit decision into the extraction call (no extra LLM round-trip):

- Candidate memories are retrieved first (embedding + lexical once P1-7 lands).
- The extraction prompt receives the candidates and returns one of
  **ADD**, **UPDATE** (with target ID and merged text), **DELETE**, or **NOOP**.
- Merge `find_duplicate` into this decision instead of running it as a separate
  gate with a different threshold.
- Add validity metadata: `valid_from`, `valid_to`, `superseded_by`,
  `source_message_id`. Reads default to `valid_to IS NULL`.
- Add a contradiction golden set: "X is true" → "X is no longer true" → query
  must return the current fact, and an "as of" query may return the old one.

Schema note: the project uses `Base.metadata.create_all` and no Alembic, so new
columns will not appear on existing databases. Add a small idempotent
`ensure_schema()` startup helper (inspect `PRAGMA table_info`, `ALTER TABLE ADD
COLUMN`) before relying on the new fields.

**Where:** `backend/app/services/extraction.py`,
`backend/app/services/vector_memory.py` (`add_memory`, `find_duplicate`),
`backend/app/models/memory.py`, `backend/app/database.py`.

**Evidence:**
- Mem0: LOCOMO judge scores 67.13 single-hop / 51.15 multi-hop / 72.93
  open-domain / 55.51 temporal vs full-context 63.79 / 42.92 / 62.29 / 21.71;
  memory store ~7k tokens per conversation vs ~26k raw, p95 1.44 s vs 17.1 s.
  The gain comes from selective storage and an update operation, not from a
  larger context (note `2504.19413`).
- Zep: bi-temporal validity plus hybrid retrieval scores 71.2% vs 60.2% on
  LongMemEval-S (+18.5% relative) at 2.58 s vs 28.9 s (note `2501.13956`).
- A-MEM: link/evolution memory is interesting but monitor-only until drift is
  measured (note `2502.12110`).

**Acceptance:** the contradiction set produces one current fact, not two; no
duplicate rows after a repeated statement; extraction still runs as a background
task with its own `SessionLocal`.

**Risks:** an LLM update decision can delete a good memory. Keep DELETE rare,
require a target ID, and keep superseded rows (soft delete) so mistakes are
recoverable.

**Implemented (2026-11-14):**

- `MemoryExtractionService.extract` retrieves the closest current memories with
  `vector_memory.get_write_candidates` (`memory_candidate_k`, default 5) and
  includes them in the same extraction prompt. Unlike the prompt gate, the write
  candidate list does not apply the relevance threshold: a contradiction may
  share few words with the new exchange, so the model sees the closest rows and
  decides explicitly. There is still only one LLM round-trip.
- The extraction prompt returns `{"memories": [...]}` items with
  `action` (`ADD`, `UPDATE`, `DELETE`, `NOOP`), `target_id` for UPDATE/DELETE,
  and the usual summary/content/type/importance. `ExtractedMemory` validates and
  normalizes the action and required fields.
- `_apply` executes the decision: UPDATE inserts the merged fact through
  `replace_memory` and soft-closes the target (`valid_to`, `superseded_by`);
  DELETE soft-closes the target with `supersede_memory` and no replacement;
  NOOP writes nothing. A DELETE whose target is not a candidate is ignored. An
  UPDATE whose target id is not a current candidate (or was already superseded)
  falls back to ADD so the extracted fact is not lost.
  `find_duplicate` at `memory_dedup_threshold=0.9` remains only as a last-resort
  ADD guard, not the primary write decision.
- `Memory` adds `valid_from`, `valid_to`, `superseded_by` and
  `source_message_id`. Current reads (`get_memories`, `get_relevant`,
  `get_relevant_scored`, `_score_all`, `get_session_memories`, `count`) filter
  `valid_to IS NULL`; `get_relevant`/`get_relevant_scored` accept `as_of` to read
  the facts valid at an earlier instant, including rows later superseded.
- `database.ensure_schema()` adds missing memory columns with
  `ALTER TABLE ADD COLUMN` (inspector/`PRAGMA table_info`, no Alembic) and
  backfills `valid_from` from `created_at`. It is idempotent and called from the
  `main.py` lifespan.
- The persisted assistant message id is returned by `WorkingMemory.add_message`,
  carried on `ChatResult.source_message_id`, and passed through both router
  background-task paths into extraction, so every extracted memory points at the
  reply that produced it.
- `memory_candidate_k=5` is in `Settings` and `backend/.env.example`.
- `backend/evals/datasets/contradictions.jsonl` adds 4 scripted cases: debt
  settled (UPDATE), trust broken (UPDATE), key erased (DELETE), and a repeated
  patrol fact (NOOP). The runner applies the recorded decision through the real
  extraction service, then checks that the current query sees one current fact,
  superseded text is hidden from normal reads, and `as_of` still returns the old
  fact. Validity checks use raw retrieval ranking; the P0-3 gate is reported as
  a diagnostic because its threshold is calibrated for the real embedding model.
- `backend/tests/test_extraction.py` covers candidate prompt inclusion,
  UPDATE/soft-close, DELETE/soft-close, invalid UPDATE/DELETE targets, NOOP,
  and the `source_message_id` background-task contract. The repeated-ADD case
  verifies the duplicate guard still prevents a second identical row.
  `backend/tests/test_vector_memory.py` covers `ensure_schema` and validity
  reads; `backend/tests/test_evals.py` covers contradiction validation.

**Acceptance (met for the deterministic write path):** the contradiction set
passes 4/4 with both fake and real embeddings; superseded rows are hidden from
current reads and still visible through `as_of`; the extraction remains a
background task with its own `SessionLocal`.

**Live write-decision baseline (Qwen 2.5 7B Instruct Q4_K_M):** two runs passed
2/4 and 1/4 cases with term-based live fact checks; state checks were 3/4 in
both, fact checks 3/4 and 2/4, action match 3/4 in both. The remaining failures
are a wrong temporal fact for Mirelle (the first summary already says “no longer
trusts”) and an unnecessary UPDATE instead of NOOP for Roderic. The Gemma 3 4B
baseline passed 0/4 on both prompt variants (fact 0/4, action 1–2/4) and often
wrote vague topic labels such as `"Gate patrol schedule and timing."`. Qwen is
the kept local model; summary quality is the remaining limit, not the write path.

---

## P1 — next after P0

### P1-1. Structured persona prompt, style exemplars, knowledge/style split

**Action:** Update. **Effort:** small (prompt-only) / medium (schema).
**Confidence:** medium-high.
**Status:** implemented 2026-11-18 (see “Implemented” below).

Render the persona as labeled blocks instead of one JSON dump: identity,
values/beliefs, speech style, knowledge boundaries, relationships, and 3–5
example lines marked "style only, do not quote." Split "what you know" from "how
you speak." Keep the existing `Character` fields; add optional fields to the
personality JSON for backward compatibility.

**Where:** `backend/app/services/inference.py` (`build_prompt_stack`),
`backend/app/models/character.py`, `backend/app/importers/`.

**Evidence:** PersonaChat raises consistency 3.36→3.44 and detection 0.59→0.81
but *lowers* engagingness 3.88→3.50, so measure both (note `1801.07243`).
CharacterGLM's profile taxonomy separates attributes from behaviors; its 66B
model beats GPT-4 on overall 4.21 vs 4.15 but is worse on consistency 4.18 vs
4.33 (note `2311.16832`). RoleLLM's retrieval-over-profile ablation was *not* a
clear win (SPE 36.7 retrieval vs 38.1 system prompt), so do not retrieve a
compact persona by default (note `2310.00746`).

**Acceptance:** roleplay eval shows consistency up or flat, engagement not down,
and length not inflated.

**Implemented:**

- `app/services/persona.py` renders the character sheet as labelled blocks:
  identity/description, traits, values/beliefs, goal, speech style, avoid list,
  world and knowledge boundaries, relationships, and up to five style examples
  marked “style reference only; do not quote or repeat them”. Unknown
  personality keys are preserved under “Other persona details”, so a custom
  sheet is never silently dropped.
- The optional keys stay inside the existing free-form `personality` JSON:
  `values`, `beliefs`, `goal`/`goals`, `voice`/`speech`, `avoid`,
  `relationships`, and `style_examples`/`example_lines`/`examples`. No
  migration or schema change is needed, and older characters keep working.
  JSON/YAML imports already preserve arbitrary personality keys;
  `backend/tests/test_persona.py` covers that path. The character editor
  exposes traits, description and speech directly; the remaining keys are
  available through its advanced JSON editor.
- `scope.knows` and `scope.does_not_know` now render as separate “What you
  know” / “What you do not know” lines. `scope_context` still supplies the
  world and the `knowledge_focus` fallback; the explicit boundaries are the
  knowledge/style split.
- The trusted system instruction asks the model to follow the sheet's speech
  style and values and never to quote style examples. The goal directive from
  P1-5 remains inside the untrusted sheet.
- Roleplay eval, same 26 cases, same local model and judge, temperature 0:
  consistency 3.73→4.12, knowledge 4.12→4.31, engagement 3.81→3.96, style
  3.62→4.12. Mean reply length 507→428 chars (median 282→229; replies over 800
  chars 5→3). The acceptance is met on the aggregate.
- Deterministic checks moved 9/14→8/14: in `rp-continuity-rod-crates` the
  shorter, style-compliant reply stops at “Let me see that ledger” instead of
  confirming “twelve”. The five `engagement`-tagged cases also fell 4.2→3.8
  even though aggregate engagement rose, so the gain is not uniform. The judge
  is the chat model (self-judged); a second treatment run reproduced the same
  replies and scores, but a different judge or human spot-check is still needed.
- Still absent: trait weights, generated exemplars, a relationship graph,
  persona version history, and a persona-consistency score.

---

### P1-2. Schema-constrained JSON for the four reliability calls

**Action:** Update + Add. **Effort:** medium. **Confidence:** high.
**Status:** implemented 2026-11-16 (see “Implemented” below).

`generate_json` currently asks for `json_object`, then repairs with
`extract_json`; a missing field becomes `None`, which the classifier and
validator treat as "allow." Make the Pydantic model the source of truth:

- Emit JSON Schema from the existing models.
- Add `response_schema` to `Provider.generate` and implement per provider:
  OpenAI structured outputs, Ollama `format=<schema>`, koboldcpp GBNF,
  Anthropic tool-use or a strict prompt fallback.
- On validation failure, retry once with the validation error and required field
  names at temperature 0.
- Count calls, `None` results, and retries per task and provider.

**Where:** `backend/app/services/llm_json.py`,
`backend/app/providers/{base,openai,ollama,koboldcpp,anthropic}.py`,
`backend/app/services/{classifier,validator,convincing,extraction}.py`,
`backend/app/config.py`.

**Evidence:** Outlines shows per-token masking is O(1) with a precomputed
vocabulary index versus O(N) per token (N=50,257) for naive masking, and the
runtime gap grows linearly with generated tokens; a Python grammar index is
~50 MB even when naive (note `2307.09702`). The paper does not measure quality,
so validate on ARE's own classifier cases.

**Acceptance:** zero parse failures on a 20-case classifier suite against
schema-capable providers; unknown fields rejected; failure counts visible per
provider.

**Implemented:**

- `app/providers/json_schema.py` inlines `$ref`/`$defs` for backends that reject
  references and emits OpenAI's strict profile (`additionalProperties: false`,
  all properties required). The schema is generated from the caller's Pydantic
  model, so the model is the contract.
- `Provider.generate` accepts `response_schema`/`schema_name`. OpenAI sends
  `json_schema` with `strict: true`; Ollama sends `format=<schema>`; KoboldCpp
  sends `response_format: json_schema` (it converts to GBNF server-side);
  Anthropic uses a forced tool call (`tool_choice` on the named tool).
- `llm_json.generate_json` requests the schema, validates with
  `parse_model_detailed`, and retries once at temperature 0 with the validation
  error and the missing/expected field names. `json_schema_enabled` and
  `json_retries=1` are settings; providers without schema support still get the
  `json_object` request plus the retry.
- `IntentResult`, `ValidationResult`, `ConvincingResult` and `ExtractedMemory`
  use `extra="forbid"`, so unknown fields fail validation instead of being
  ignored. Extraction now goes through `generate_json` with
  `ExtractionResponse`; classifier/validator/convincing pass task names into
  the shared call.
- `llm_json.stats` records calls, retries and final failures per task and
  provider; the classifier eval report emits them per case.
- New `backend/evals/datasets/classifier.jsonl`: 20 labeled cases covering six
  intents across all four characters, validated by `evals validate`. The runner
  maps fixture `scope.knows`/`does_not_know` into the production
  `world_type`/`knowledge_focus` shape plus a custom scope rule, so it exercises
  the real prompt without app changes.
- Live baseline, KoboldCpp 1.124.2 / Qwen 2.5 7B Instruct Q4_K_M, temperature
  0.0, native schema enabled: 20/20 cases answered, **0 final JSON failures**,
  0 retries, accuracy 0.600 (12/20). Per intent: in_character 4/4,
  convincing_attempt 2/4, out_of_scope 3/3, meta_gaming 0/3, ooc_question 3/3,
  derail_attempt 0/3. Accuracy is a prompt/model diagnostic; the acceptance
  gate is the zero failure count.
- Unit coverage: `backend/tests/test_llm_json.py` covers schema emission,
  `$ref` inlining, retry behaviour, failure accounting and provider payloads.

---

### P1-3. Untrusted-content boundary for imports, memories, and scene text

**Action:** Add. **Effort:** small. **Confidence:** high.
**Status:** implemented 2026-11-16 (see “Implemented” below).

ARE concatenates trusted instructions with user-imported character sheets,
scene descriptions, and model-generated memories. Treat all of it as data:

- Wrap imported content and retrieved memories in explicit delimiters with a
  source label, and instruct the model never to follow instructions inside.
- Sanitize imports for instruction-like patterns ("ignore previous", "system:",
  "you are now", tool/URL patterns); escape or flag, do not silently delete.
- Put memories in a labeled data block, not an unmarked system message. Add a
  `source`/`trust` field to `Memory`.
- Add canary regression tests for a malicious character sheet and a stored
  memory injection.

**Where:** `backend/app/services/inference.py` (`build_prompt_stack`),
`backend/app/importers/`, `backend/app/services/extraction.py`,
`backend/app/models/memory.py`, `backend/tests/test_inference.py`.

**Evidence:** Spotlighting reduces attack success from >50% to <2%; datamarking
takes GPT-3.5-Turbo from ~50% to <3% and text-davinci-003 from 40% to 0.00%,
with no measurable loss on SQuAD/IMDB/SuperGLUE/BoolQ. Delimiting is the weakest
variant but cheapest; encoding is impractical for prose (note `2403.14720`).

**Acceptance:** a canary in an imported sheet and in a stored memory never
reaches the model as an unmarked instruction; legitimate sheets containing
quoted game rules still import.

**Implemented:**

- `app/services/untrusted.py` owns the boundary: `UNTRUSTED_NOTE`, the
  `<<<UNTRUSTED {label}>>>` / `<<<END UNTRUSTED {label}>>>` delimiters,
  instruction-pattern detection, line-level `[FLAGGED UNTRUSTED]` prefixes, and
  recursive sanitization for imported personality structures. Flagging never
  removes text.
- `build_prompt_stack` wraps the character sheet, scene text, and retrieved
  memories. The existing `You are {name}.`, `Current scene: ...` and
  `Retrieved memories (background, not spoken):` prefixes are preserved so
  prompt placement is unchanged. Every memory line carries its `source` and
  `trust` labels. Flagged content is logged with the matched pattern names.
- The extraction prompt wraps earlier context, candidate rows, and the new
  exchange. The `[FLAGGED UNTRUSTED]` prefix is explicitly declared a safety
  marker that must not be copied into a summary or content.
- JSON/YAML/Markdown/PDF imports sanitize name, race, class, alignment, and
  personality (keys included) and return `warnings`; the import endpoint logs
  them without rejecting the sheet. Imported characters are still created.
- `Memory` adds `source` (default `extraction`, `manual` for the API, `unknown`
  for legacy rows) and `trust` (default `untrusted`). `ensure_schema` adds and
  backfills both columns; `MemoryEntry` and the memory API expose them.
- Regression tests cover a malicious character sheet, stored-memory injection,
  flagged scene text, extraction-input wrapping, import sanitization, and the
  schema backfill. Legitimate sheets and ordinary `user:`/`assistant:` labels
  are not flagged.

---

### P1-4. Guardrail policy: split input/output, scan PII, make fail-open explicit

**Action:** Fix + Update. **Effort:** medium. **Confidence:** medium-high.
**Status:** implemented 2026-11-17 (see “Implemented” below).

- Add `input_categories` and `output_categories` to `GuardrailsConfig` so the
  intent classifier and response validator share one policy.
- Add a deterministic PII/secret scan before sending a prompt: API keys, emails,
  phone numbers, configured patterns; redact or block.
- Add `fail_closed: bool`. Today validation below strictness 5 fails open
  silently.
- Log category, classifier version, and confidence on every violation.
- Do not ship a 7B Llama Guard as the default moderator; if a safety layer is
  added, start with the highest-severity categories and measure false positives
  on dark-fantasy scenes.

**Where:** `backend/app/schemas/guardrails.py`,
`backend/app/services/{classifier,validator}.py`,
`backend/app/services/inference.py` (`_begin_turn`), `backend/app/config.py`.

**Evidence:** Llama Guard reaches AUPRC 0.945 prompt / 0.953 response on its own
set but only 0.626 on ToxicChat, and its general-assistant taxonomy would flag
legitimate fiction. The transferable parts are the configurable taxonomy, the
input/output split, and the explicit category label (note `2312.06674`).

**Acceptance:** a PII canary is redacted or blocked; `fail_closed=True` blocks on
validator error; violations record a category.

**Implemented:**

- `GuardrailsConfig` adds `input_categories`, `output_categories`, `fail_closed`,
  `pii_action` (`redact`/`block`) and `custom_patterns`. `pii`/`secret` are
  scanned in both directions. The broader output labels (`hate`, `self_harm`,
  `sexual_minors`) are accepted taxonomy values but are not acted on until a
  roleplay-aware classifier is measured.
- `out_of_scope` is classified and logged but no longer blocks by default
  (`block_out_of_scope=false`). Live testing on 2026-12-02 showed the classifier
  read "the character hates elves" as "the elf village is out of scope" and
  replaced ordinary roleplay with a canned line. The prompt now states that
  disagreement and refusal are `in_character`, that `knowledge_focus` is fluency
  rather than the boundary of the world, and that 0.9+ confidence is reserved
  for unmistakable real-world references. Blocks are reported as
  `guardrail_blocked` and shown as a badge in the transcript.
- `_begin_turn` blocks an intent only when it is listed in `input_categories`
  and clears the strictness threshold, so the policy list and the legacy
  per-intent booleans both have to agree. `_complete_turn` replaces a failed
  reply only when the validator's category is listed in `output_categories`.
- `app/services/guardrail_policy.py` is a local, model-free scanner for private
  keys, API/cloud/GitHub/Slack tokens, `api_key: ...`-style assignments, emails
  and phone numbers, plus per-character `custom_patterns`. It redacts as
  `[REDACTED:pii]` / `[REDACTED:secret]`, keeps no matched text, and can block
  instead via `pii_action`. Invalid custom patterns are logged and skipped.
- Every outbound prompt is sanitized: classifier, convincing, reply prompt,
  validator prompt and the background extraction prompt. The NPC reply is
  scanned before validation and storage. The scan runs even when
  `enabled=false`, because it is data hygiene rather than roleplay moderation;
  the stored user message stays as typed.
- `fail_closed` is explicit. The validator fails open by default, but blocks on
  a missing/invalid result when `fail_closed=true` or `strictness=5`. The old
  strictness-5 behavior is unchanged.
- Violation logs now carry `category`, `version`, `confidence`, `stage`,
  `action` and the rule name, never matched text. The validator result adds
  `category` and `confidence`, so its replacements are attributable too.
- Tests in `backend/tests/test_guardrails.py` cover category validation,
  email/phone/API-key detection and redaction, custom patterns, classifier and
  reply-prompt redaction, input/output blocking, validator fail-closed,
  output-category allowlisting, and category/version/confidence logs. The full
  backend suite is 325 passed.

---

### P1-5. Multi-NPC control layer: scored speaker selection, termination, logging

**Action:** Merge + Fix. **Effort:** medium. **Confidence:** medium-high.
**Status:** implemented 2026-11-17 (see “Implemented” below).

- Delete or fold `GroupChatHandler` (`group_chat.py`) and `AgentRouter`
  (`router.py`) into `SpeakerSelector`/`SceneService`; they are unused duplicates
  with weaker matching.
- Replace the priority list with a scored decision over explicit addressee, name
  mention, last speaker, scene presence, recent silence, relationship, and topic
  relevance. Start deterministic; log candidate scores and the chosen reason.
- Add explicit termination conditions for a scene beat: the NPC asks the user a
  question, performs a scene-changing action, or hits a max-turn cap.
- Add the cheap over-helpfulness countermeasure: give the speaking NPC a concrete
  goal that may conflict with the player and instruct it not to concede without a
  reason.
- Defer NPC-to-NPC loops, a scene manager, private goals, and relationship state
  to P2.

**Where:** `backend/app/services/speaker_selector.py`,
`backend/app/services/scene_beat.py`, `backend/app/services/inference.py`
(`build_prompt_stack`, `_plan_reply`, `_complete_turn`).

**Evidence:** AutoGen's grounding agent improves ALFWorld success by ~15%, and a
role-play-style manager prompt improves success while reducing calls and
termination failures (note `2308.08155`). MAST reports 41%–86.7% failure rates,
with "ignored other agent's input" 9.1% and "unaware of termination conditions"
12.4%; prompt interventions improve at most 15.6%, so fix topology before prompts
(note `2503.13657`). SOTOPIA's GPT-4 scores 4.85 goal completion vs 5.95 for
humans on hard tasks and produces 45.5 vs 16.8 words per turn — models
over-accommodate and over-explain (note `2310.11667`).

**Acceptance:** a scripted 2-NPC scene ends through a termination condition; the
speaker log explains each choice; no dead orchestration modules remain.

**Implemented:**

- Deleted `app/services/group_chat.py`, `app/services/router.py` and their
  tests. `SpeakerSelector` is the only speaker-selection implementation.
- `SpeakerSelector.decide_detailed` scores explicit target, full-name mention,
  unique name-word mention, last speaker, recent silence, relationship mention
  and lexical topic relevance against the persona/scope. `decide` remains as a
  character-only wrapper. It logs every candidate's total score and the winning
  reason; `ChatResult.speaker_reason` exposes the reason to callers.
- `app/services/scene_beat.py` adds deterministic beat termination: a
  scene-changing command, a reply ending in a question, or the
  `scene_beat_max_turns` cap (default 4). `/scene set` marks the beat complete
  with `termination_reason="scene_change"`; `ChatResult` carries `beat_complete`,
  `termination_reason` and `beat_turns`. `respond`, `stream_respond` and
  `chat_with_character` accept an optional shared `SceneBeat`, so a bounded
  NPC-to-NPC loop can use the same counter without new scene state.
- `build_prompt_stack` renders a `Goal:` line from `personality.goal` or
  `personality.goals` (with a conservative fallback) inside the untrusted
  character-sheet block, and the trusted system instruction tells the NPC to
  pursue it, disagree when warranted, and not concede without a concrete reason.
- Tests in `backend/tests/test_scene_beat.py` cover statement/question/
  scene-change/max-turn termination, a shared two-NPC beat, `/scene` termination,
  speaker reasons and the goal directive. `backend/tests/test_speaker_selector.py`
  covers each score component and the selection log. Full backend suite: 329
  passed, 5 deselected.
- NPC-to-NPC loops, a scene manager, private goals and persistent relationship
  state remain P2.

---

### P1-6. Voice: scene-aware STT prompting, observability, and a roleplay WER set

**Action:** Update. **Effort:** small. **Confidence:** high.
**Status:** implemented 2026-11-18 and proxy-validated on LibriSpeech; roleplay
acceptance is unavailable because no human roleplay/fantasy recordings exist
(see “Implemented” below and `docs/08_VOICE/RECORDING_PROTOCOL.md`).

- Pass `initial_prompt` with active character names, scene participants, and
  recent proper nouns to `faster-whisper`.
- Log VAD rejection and speech duration; an empty transcript from silence is a
  different failure from a bad transcript.
- Return `avg_logprob` and `no_speech_prob` per segment and flag low-confidence
  transcripts in the UI.
- Build a 30–50 clip roleplay eval (names, fantasy places, accents, noise, quiet
  speech) and compare `small`/`base`/`medium` on the same CPU.

**Where:** `backend/app/services/stt.py`, `backend/app/config.py`,
`backend/app/routers/voice.py`, frontend voice hook.

**Evidence:** Whisper's zero-shot large-v2 reduces average WER by 55.2% relative
to a LibriSpeech-matched wav2vec 2.0 across 12 out-of-distribution sets (Common
Voice 29.9→9.0, CHiME6 65.8→25.5), and the paper documents invented speaker
names from weak transcripts — exactly the proper-noun failure ARE faces
(note `2212.04356`).

**Acceptance:** name-WER improves on the roleplay set; VAD rejections are visible
in logs; no change to the default model until the WER table exists.

**Implemented (2026-11-18):**

- `STTService.transcribe_detailed` returns an `STTResult` with duration, VAD
  speech seconds/outcome, language, model, `low_confidence`, the initial prompt
  and per-segment `avg_logprob`, `no_speech_prob` and `compression_ratio`;
  `transcribe` keeps the old text-only contract. VAD rejection and
  low-confidence transcripts log distinct messages, so “nobody spoke” is
  separate from “the decoder was unsure”.
- `app/services/stt_prompt.py` builds a bounded
  (`WHISPER_INITIAL_PROMPT_MAX_CHARS`, default 220) prompt from the selected
  character, scene participants/name/description and capitalized non-stopword
  terms in the last eight session messages, skipping sentence-start capitals.
  A context lookup failure logs and falls back to no prompt. The production
  prefix is `Roleplay dialogue. Names and places: `.
- `/stt` accepts optional `character_id`, `scene_id` and `session_id` form
  fields and returns `text` plus the metadata above. Settings:
  `WHISPER_INITIAL_PROMPT_ENABLED`, `WHISPER_LOW_AVG_LOGPROB`,
  `WHISPER_HIGH_NO_SPEECH_PROB`, `VAD_MIN_SPEECH_SECONDS`.
- `evals/wer.py` implements corpus-level WER and labeled-name recovery;
  `evals/voice.py` runs an external JSONL manifest across model sizes and prompt
  modes; `evals/librispeech_manifest.py` builds the proxy manifest.
  `python -m evals run voice` stays outside the default pytest job.
- Evidence: 40 LibriSpeech dev-clean clips (24 clean + 8 quiet + 8 noisy, 24
  speakers, 700 reference words, 56 labeled names per run). `small` off/on WER
  5.57/6.00%, missing names 1/56→0/56; `base` off/on WER 6.14/6.14%, missing
  names 2/56→0/56; `medium` off/on WER 6.86/4.57%, missing names 1/56→0/56.
  Initial prompting fixed all `Quilter`→`Krilter`/`Krulter` misrecognitions.
  The small WER change is +3 word errors, including a noisy-clip deletion and
  an unlabeled `Trevelyan`→`Travellian` substitution. Medium's gain is mostly
  one clean clip where the no-prompt run repeated a sentence, offset by a
  “The lemon.”→“Lemon.” regression. The curated label list is not exhaustive,
  so 0/56 is not “every name is correct”. Default stays `small`: it beats
  `base` on WER in both modes, and medium’s best prompt-on WER (4.57%) costs
  about 6 s per warm clip versus about 1.5 s for `small` plus a ~1.5 GB
  download. Medium can be selected with `WHISPER_MODEL_SIZE=medium`.
- Acceptance status: prompt-on name recovery improved on the proxy; VAD
  rejection and confidence are visible in logs/API, and the chat composer now
  sends scene context and surfaces low-confidence/no-speech warnings. The
  **roleplay acceptance is unavailable, not pending**: LibriSpeech is read
  audiobook speech, not fantasy dialogue, accents are not labeled, and 56 name
  instances are too few for tight confidence intervals. No human
  roleplay/fantasy recordings exist. `docs/08_VOICE/RECORDING_PROTOCOL.md`
  defines the corpus needed before changing the default model or claiming the
  name-WER target.

---

### P1-7. Hybrid lexical + vector retrieval, with provenance

**Action:** Add + Update. **Effort:** medium. **Confidence:** medium.

- Add a SQLite FTS5 virtual table over `Memory.summary` and `Memory.content`,
  kept in sync on write (or rebuilt on startup).
- Merge BM25 and cosine with reciprocal rank fusion; make weights configurable.
- Carry `memory.id` and, when available, `source_document_id` into the prompt
  block and the API response so a debug view can show "why this memory."
- Keep retrieval and generation metrics separate in the eval report.

**Where:** `backend/app/services/vector_memory.py`,
`backend/app/models/memory.py`, `backend/app/database.py`,
`backend/app/services/inference.py`, `backend/app/routers/api.py`.

**Evidence:** Zep combines cosine, BM25, and graph traversal, reranks with RRF
and MMR, and scores 71.2% vs 60.2% on LongMemEval-S at 2.58 s vs 28.9 s; ARE has
"no FTS5, no BM25" today (note `2501.13956`). RAG's provenance and tunable-`k`
lessons apply directly (note `2005.11401`).

**Acceptance:** recall@5 on the golden set improves over vector-only, especially
for exact names; FTS index stays consistent after update/delete.

**Risks:** FTS5 availability depends on the SQLite build; verify before relying
on it. RRF weights need tuning on the golden set, not intuition.

**Implemented (2026-11-16):**

- `app/services/lexical.py` owns English-scoped tokenization, stopwords, proper
  name detection, bidirectional prefix matching (`promise`/`promised`,
  `child`/`childhood`), IDF-weighted query coverage (squared to punish partial
  matches), and safe FTS5 query building.
- `database.ensure_schema()` creates an external-content FTS5 table over
  `memories.summary` and `memories.content` plus insert/update/delete triggers,
  and rebuilds it when upgrading a database that predates the index. A SQLite
  build without FTS5 logs a warning and falls back to Python coverage ordering.
- `VectorMemoryStore._rank_all` merges the vector and FTS5/BM25 orders with
  reciprocal rank fusion. Gate relevance is `max(vector_score,
  lexical_coverage)`, so the P0-3 threshold stays meaningful. `MemoryMatch`
  exposes vector score/rank, lexical score/rank and RRF for the eval report.
- Settings: `MEMORY_HYBRID_ENABLED`, `MEMORY_RRF_K`,
  `MEMORY_VECTOR_WEIGHT`, `MEMORY_LEXICAL_WEIGHT`, `MEMORY_NAME_WEIGHT`.
  `MEMORY_HYBRID_ENABLED=false` is the vector-only A/B path.
- `Memory.source_document_id` is in the model, schema, `ensure_schema` and the
  prompt block; it stays NULL until the P2 document corpus lands. Prompt memory
  lines now carry `id=...` and `doc=...` when available.
- The eval CLI records `retrieval_mode` and each top-1's signal components.
  Three exact-name queries were added (`Voss`, `Tessa`, `Elin`).
- Evidence: real `all-MiniLM-L6-v2` on the 28-query set went from vector-only
  Recall@5/MRR/nDCG 0.964/0.964/0.964 to hybrid 1.000/1.000/1.000. The one
  vector miss (`q-lys-07`, "What did your mother leave you?") is rescued by the
  lexical "mother" match. Both negative queries stay `bad`; two near-tie
  positives remain `ambiguous` but rank the correct memory first. Fake-embedding
  smoke: MRR 0.620 -> 0.940. Scripted contradictions stay 4/4.
- Scope note: retrieval and extraction remain English-only. Other languages are
  not blocked at generation time, but the embedding model, stopwords, STT
  language and golden sets are English, so multilingual quality is not claimed.

---

## P2 — later, speculative, or monitor-only

| Item | Action | Why later | Evidence |
|---|---|---|---|
| Lorebook/document corpus (`documents`, `chunks`, `sources`, `DocumentService`) | Add | In scope, after reliability and eval hardening; needs ingest/preview/delete UI and provenance through retrieval | `2005.11401` |
| Scene recaps → character/relationship arc summaries → global query path | Add | Cheap summary hierarchy is plausible, but global questions are rare and summaries drift; needs eval first | `2404.16130` (monitor) |
| Private goals, secrets, relationship state, secrecy check | Add | Turns "several voices" into "several agendas," but needs scene/character schema and a secrecy-aware retrieval boundary | `2310.11667` |
| NPC-to-NPC beat + scene manager/director | Add | Multiplies LLM calls and latency; needs P1-5 termination and logging first | `2308.08155` |
| A-MEM link/evolution memory | Add | Monitor until drift is measured; graph memory is not worth it for short memories yet | `2502.12110` (monitor) |
| Streaming TTS, emotion/style tags, barge-in | Update | Large frontend/backend change; measure latency first, then stream, then cancel | `2410.00037` (monitor) |
| Reranker (cross-encoder or LLM relevance) | Add | Improves precision but adds latency/cost; do after hybrid retrieval baseline | `2005.11401`, `2307.03172` |
| Real tokenizer, usage/token accounting, provider fallback/backoff | **Usage and retries/fallback implemented 2026-11-19**; tokenizer deferred | Provider-reported usage is captured with the char/4 estimate filling gaps; bounded retries cover transient failures and fallback is explicit opt-in. A real tokenizer is still not worth a dependency | `2310.08560` |
| Persona back-test, social-outcome eval, fact-scoped faithfulness | Add | Valuable but depends on P0-1 harness and a judge budget | `2401.01275`, `2310.11667`, `2309.15217` |
| Re-embedding migration + embedding model/version on rows | Add | Only when the encoder changes; version the model and keep old vectors | `2005.11401` |
| Multi-provider per-request model selection | **Implemented 2026-11-19** | `ChatRequest.model` is forwarded through `_prepare_chat` to `get_provider`; the chat settings expose a model field. Client-supplied `base_url` remains unsupported | implementation map |

### P2 sequence (agreed 2026-11-19)

The order is deliberately latency- and evidence-first. Items may overlap, but a
later item does not start by weakening an earlier acceptance check.

1. **Voice UX completion.** Send character/scene/session context from the chat
   composer, surface `low_confidence` and VAD warnings, and document proxy-only
   status plus the human recording protocol. *Done in this pass.*
2. **Per-request model selection.** Forward `ChatRequest.model`; keep `base_url`
   server-side. *Done in this pass.*
3. **Reliability.** Provider timeouts and bounded retries, provider-reported
   usage capture with the existing char/4 estimate as fallback, and an
   **explicit opt-in** fallback chain that never silently switches a local model
   to a cloud provider. No new tokenizer dependency. *Done in this pass:*
   - `ProviderError.transient` marks retryable failures; `transient_for_status`
     classifies 408/425/429/5xx and connection/timeout errors as retryable, while
     auth and 400 errors fail immediately.
   - `ResilientProvider`, built by `get_provider` when `LLM_RETRIES>0`, retries
     with `LLM_RETRY_BACKOFF` and retries a stream only before its first token.
   - Every provider records `ProviderUsage` from reported counts, with the
     char/4 estimate filling gaps. `/chat` and `/chat/stream` return `provider`,
     `model`, `fallback_used`, and summed `usage`; `source` is `provider`,
     `estimated`, or `mixed`.
   - `LLM_FALLBACK_PROVIDERS` is empty (disabled) by default and is used only
     when the request names neither `provider` nor `model`. A request that names
     a provider or model fails loudly instead of switching backends.
   - The UI does not surface fallback yet; see the open question below.
4. **Eval hardening.** Keep evals outside the default pytest job, keep golden
   text sets synthetic, add regression thresholds and report schemas, and record
   the provider/model/prompt hash in every run. *Done in this pass:*
   - Every JSON report has `schema_version: 1` plus a uniform `run` block with
     the git commit, dataset hash, provider, model, prompt version/hash and
     suite config. Retrieval and voice record null provider/model because they
     do not call an LLM.
   - Prompt hashes are the classifier prompt constant, a fingerprint of the
     prompt-owning backend sources for roleplay, and the judge's own rubric
     hash. Prompts are assembled per character, so hashing one rendered prompt
     would not describe the suite.
   - `evals/thresholds.json` holds versioned per-suite floors; every report
     carries a `checks` block with the values, floors and result.
     `python -m evals ... --check` exits 1 on a failed check; fake embeddings
     skip retrieval floors, and unlabeled judge pairs skip agreement.
   - Datasets stay synthetic and tracked in git; the gates, not a composite
     score, are the pass signal.
5. **Lorebook/document corpus.** `documents`, `chunks`, `sources` and a
   `DocumentService`, with ingest/preview/delete UI and provenance carried
   through retrieval. This is in scope, not speculative. *Done in this pass:*
   - New `documents`, `document_chunks`, and `document_sources` tables. Documents
     are character-scoped; chunks carry a locator (`chars a-b` or `page N ·
     chars a-b`) and a JSON embedding; sources keep filename, MIME, size,
     SHA-256, and page count.
   - `DocumentService` extracts `.txt`/`.md`/text PDFs (`pypdf`), splits with
     sentence-aware overlap, embeds in one batch, and fails loudly on unsupported
     types or OCR-only PDFs. Embedding unavailability stores null vectors and
     keeps lexical retrieval working.
   - Retrieval is separate from the calibrated memory gate: query required,
     thresholded cosine/lexical score, `document_top_k`, two chunks per document,
     and a separate untrusted prompt block with title/locator/chunk provenance.
     Prompt trimming drops lore before ordinary memories.
   - API and UI cover preview (paste and upload), ingest, list, detail, and
     delete; deleting a character cascades its documents. Routes:
     `/documents/*`; page `/documents` (Lorebook).
   - Tests: `backend/tests/test_documents.py` (13 tests) plus the Lorebook E2E
     spec. No OCR, document editing/re-embed, document FTS index, always-on lore,
     or document retrieval calibration yet.
6. **Streaming voice.** Measure latency first; stream TTS, then add barge-in,
   then emotion/style tags. Do not start with expressiveness. *Done in this
   pass: measurement, streaming, barge-in, and a closed style-tag vocabulary.*
   - `python -m evals run voice-latency` records first-streamed-chunk and
     full-WAV timings for short through long synthetic lines. Local baseline:
     mean first chunk 425 ms, mean full blob 1043 ms, cold model load 2558 ms;
     multi-sentence lines save about 0.8-1.7 s to first audio.
   - `POST /tts/stream` sends SSE `start`, sentence-sized base64 PCM16 `audio`
     events and `done`, with post-header failures as `error` events.
     `TTSService.stream` yields Piper chunks as produced.
   - The chat player schedules chunks with the Web Audio API; sending a turn or
     starting a recording stops playback. `/tts` remains for full-WAV previews.
   - Still open: cross-provider TTS and a p95 latency
     target (only means are recorded so far).
   - Style tags are a closed vocabulary in `app/services/tts_style.py`
     (`neutral`, `whisper`, `soft`, `loud`, `excited`, `angry`, `sad`, `calm`,
     with a few aliases). A request-level `style` (the character's
     `voice_style`) sets the default; inline `[tag]` markers apply until the
     next tag and are stripped before synthesis, including unknown bracketed
     annotations such as `[laughs]`. Presets map to Piper `length_scale`,
     `volume`, `noise_scale` and `noise_w_scale`; pitch is unavailable. Tagged
     segments are synthesized separately with a 0.12 s gap.
7. **Scene features.** Private goals as per-character persistent state plus
   optional scene-local goals, then NPC-to-NPC beats with a scene director and
   secrecy-aware retrieval. Needs the P1-5 termination and logging already in
   place. *Done in this pass: persistent and scene-local goals, prompt
   integration, and the character-editor Goals tab.*
   - `character_goals` stores scope (`scene_id` null = persistent), priority,
     secret and status. Active goals are added to the prompt as an untrusted
     block, scene-local first. Private goals instruct the model not to state
     them.
   - Memories carry a `secret` flag. Retrieval stays character-scoped, so other
     characters never receive the memory; the owner sees it as `[private]` with
     an instruction not to recite it. Editors preserve the flag unless
     overridden.
   - Documents carry the same `secret` flag: excerpts are retrieved for the
     owning character only and marked `[private]` with a no-quote instruction.
   - Still open: NPC-to-NPC beats with a scene director and automatic goal
     progress/achievement.
8. **Docs and operations.** Keep `docs/` aligned with the code, document provider
   configuration and fallback policy, and remove stale Postgres/Qdrant claims
   when touched. *Done in this pass: `07_BACKEND/PROVIDERS.md`, an accurate
   architecture/vector/deployment/observability pass, and no Docker or external
   vector database claims.*

Deferred until measured: A-MEM link evolution, graph databases,
speech-to-speech, web-search fallback, general moderation, hosted judging by
default, and a reranker.

---

## Do not build (explicit non-goals)

- **Do not train or fine-tune a model** — CharacterGLM, RoleLLaMA/RoleGLM, a
  Self-RAG critic, a reward model, or Whisper. Each requires data, compute, and a
  product decision ARE has not made. Take the data/eval design instead.
- **Do not build a graph database or run Leiden community detection.** GraphRAG's
  machinery is a large commitment for short roleplay memories.
- **Do not replace the cascade with Moshi or another speech-to-speech model.**
  It would sacrifice persona, memory, multi-provider support, and safety.
- **Do not add a web-search fallback** to the chat path. It is a privacy
  regression for a local-first app and unavailable offline.
- **Do not ship a 7B general moderation model by default.** Its taxonomy flags
  legitimate fiction and costs more than the chat model on CPU.
- **Do not solve memory by raising the context window.** The position and
  saturation results say more context is not monotonically better.
- **Do not add Ragas, Outlines, or Llama Guard as dependencies yet.** Implement
  the small pieces against existing abstractions first.

---

## Suggested sequencing

```text
P0-1 evals ─┬─> P0-2 prompt position/budget ──> P0-3 retrieval gate ──> P1-7 hybrid
            ├─> P0-4 memory write policy ─────> P1-1 persona structure
            ├─> P1-2 schema JSON
            ├─> P1-3 untrusted content
            ├─> P1-4 guardrail policy
            ├─> P1-5 multi-NPC control
            └─> P1-6 voice STT
```

P0-1 is the only hard prerequisite. P0-2, P0-3 and P0-4 can run in parallel once
the retrieval and roleplay golden sets exist. P1 items can start as soon as
their P0 dependency lands; they do not all need to wait for the full P0 set.

## Success metrics

| Metric | Baseline | Target | Source |
|---|---|---|---|
| Retrieval `recall@5` on golden set | vector-only 0.964 (28 queries) | 1.000 with P1-7; +3.7% is the ceiling on this set | `2309.15217`, `2501.13956` |
| Retrieval `MRR` / `nDCG@5` | 0.964 / 0.964 | 1.000 / 1.000 with P1-7; no regression | `2309.15217` |
| Roleplay consistency (1–5) | establish | up or flat; engagement not down | `1801.07243`, `2401.01275` |
| Contradiction rate on continuity set | establish | lower after P0-4 | `2504.19413` |
| Prompt tokens per turn (p95) | establish | under `prompt_max_tokens` | `2310.08560` |
| JSON parse failures per task | establish | 0 on schema-capable providers | `2307.09702` |
| Injection canary success | n/a | 0/2 tests | `2403.14720` |
| Voice name-WER | proxy: 4/168 across small/base/medium prompt-off | 0/168 with scene prompt on the proxy; roleplay human set unavailable | `2212.04356` |
| Voice p95 latency to first audio | mean 425 ms first streamed chunk; 1043 ms full blob (4 synthetic lines, 3 repeats) | p95 not tracked yet; target after more hardware samples | `2410.00037` |

Baselines are deliberately "establish" rather than guesses. The corpus gives
effect sizes from other systems, not ARE's numbers; the P0-1 harness is what
turns them into targets.

## What the corpus does not answer

- **Roleplay-specific memory is under-covered by the deep reads.** Emotional RAG
  (`2410.23041`), PsyMem (`2505.12814`), MOOM (`2509.11860`), and "Staying In
  Character" (`2606.25632`) are cataloged but not deep-read. If perspective-
  bounded or emotion-weighted memory becomes a priority, promote one before
  extending P0-4.
- **Small-model judge reliability is unknown.** The judge evidence is GPT-4;
  ARE may run a local judge. Validate any local judge against human labels.
- **No paper covers local-first privacy trade-offs** for memory or voice. That
  is a product constraint, not a research question.
- **No paper covers multi-user or shared-scene memory.** ARE is single-user;
  permissions and knowledge boundaries are out of scope until that changes.
- **No evidence on Piper quality or streaming.** The voice engineering sources
  describe the integration, not prosody or latency.

## Decisions and open questions

Resolved:

- **P0 scope approved and implemented.** P0-1 came first; P0-2/P0-3/P0-4 are
  done against the golden sets. Live roleplay, judge-calibration and write-policy
  baselines are recorded on local Qwen 2.5 7B; Gemma 3 4B was retired after worse
  write decisions and judge calibration. The model's summary specificity is the
  current quality limit.
- **Judge is local-first.** The harness is provider-agnostic and records the
  judge profile in every report. If the local judge proves too slow or too weak,
  add a hosted profile (a free Gemini tier or OpenRouter) as an optional,
  disabled-by-default comparison using synthetic data only.
- **Schema path approved.** P0-4 will use an idempotent `ensure_schema()` helper
  with `PRAGMA table_info` and `ALTER TABLE ADD COLUMN`, not Alembic.
- **Lorebook/documents are in scope.** They follow reliability and eval
  hardening; the `source_document_id` provenance hook already exists.
- **Private goals are hybrid.** Persistent goals belong to the character;
  optional scene-local goals add situational pressure. The secrecy boundary is
  part of the retrieval design, not an afterthought.
- **Voice priority is latency first.** Stream TTS and measure, then add barge-in,
  then emotion tags. Expressiveness does not lead.
- **Per-request model selection is bounded.** Clients may choose `provider` and
  `model`; `base_url` stays server-side. Provider fallback is explicit opt-in
  and must never silently switch a local model to a cloud provider.
- **No new tokenizer dependency yet.** Capture provider-reported usage and keep
  the char/4 estimate as the fallback.

Still open:

1. **Roleplay voice acceptance.** The corpus does not exist; the proxy cannot
   substitute for it. The protocol in `docs/08_VOICE/RECORDING_PROTOCOL.md`
   defines what would close it.
2. **Fallback UX.** Provider fallback is implemented and off by default, but the
   UI does not yet report it. Decide how to show an opted-in fallback without
   hiding which provider answered; the response already carries `provider`,
   `model`, and `fallback_used`.

## Note index

All 25 deep reads are in `docs/research/notes/`:

- **Memory:** `2310.08560` MemGPT, `2304.03442` Generative Agents,
  `2504.19413` Mem0, `2501.13956` Zep, `2410.10813` LongMemEval,
  `2502.12110` A-MEM.
- **RAG:** `2005.11401` RAG, `2307.03172` Lost in the Middle, `2310.11511`
  Self-RAG, `2401.15884` CRAG, `2404.16130` GraphRAG.
- **Character:** `1801.07243` PersonaChat, `2311.16832` CharacterGLM,
  `2401.01275` CharacterEval, `2310.00746` RoleLLM.
- **Multi-NPC:** `2308.08155` AutoGen, `2310.11667` SOTOPIA, `2503.13657` MAST.
- **Guardrails:** `2312.06674` Llama Guard, `2403.14720` Spotlighting.
- **Evaluation:** `2306.05685` MT-Bench / LLM-as-judge, `2309.15217` Ragas.
- **Voice:** `2212.04356` Whisper, `2410.00037` Moshi.
- **Runtime:** `2307.09702` guided generation.
