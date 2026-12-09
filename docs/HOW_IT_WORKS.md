# How ChatPG works

A tour from the browser down to the prompt string, for someone who wants to
understand the engine without reading every file. The player-facing walkthrough
is [USER_GUIDE.md](USER_GUIDE.md); this document is about the machinery.

## The shape of the app

ChatPG is three processes and one file:

```
browser (React 19 + TypeScript)
   │  /api/...            dev: Vite 5173 proxies /api → 8000
   ▼                      release: FastAPI serves frontend/dist and mounts the API at /api
FastAPI backend (Python 3.11+)
   │  SQLAlchemy
   ▼
backend/are.db (SQLite)          koboldcpp on :5001 (default LLM)
```

The backend owns all state. The frontend is a view: it holds no canonical
conversation, sends `POST /api/chat` or `/api/chat/stream`, and renders what
comes back. TanStack Router handles pages and TanStack Query caches API
responses under keys in `frontend/src/lib/api/keys.ts`.

There is one deployment difference. In development, Vite runs on 5173 and
proxies `/api` to the backend on 8000. In the Windows build,
`SERVE_FRONTEND=true` makes FastAPI serve the prebuilt `frontend/dist` at `/`,
register the API under `/api`, and fall back to `index.html` for page routes
(except reserved prefixes and missing files with an extension). That is why the
packaged app needs one URL and no Node.js.

## One chat turn, step by step

1. `POST /chat` lands in `backend/app/routers/api.py`. `_prepare_chat` resolves
   the selected character, adds the other participants of the scene, picks the
   provider (and an optional fallback chain), and calls `inference.respond`.
2. `_plan_reply` runs first. It checks for a DM command (`/say`, `/act`,
   `/retry`, `/scene set`, …); if one applies, it may return without generating.
   Otherwise it chooses which NPC speaks this turn.
3. `chat_with_character` → `_begin_turn`: store the user message in working
   memory, scan it for sensitive data, classify its intent, optionally evaluate
   a convincing attempt, then build the prompt.
4. `build_prompt_stack` assembles the message list (next section).
5. `provider.generate` sends it to the model. The raw reply comes back.
6. `_complete_turn` validates the reply, parses emotion, sanitises it, and
   stores the assistant message.
7. After the response is sent, a background task extracts new long-term
   memories. It opens its own `SessionLocal`, because the request's session is
   already closed.

Streaming uses `POST /chat/stream` and the same front half. It emits `meta`
(speaker, intent, provider), `token` events, an optional `replace` event if
validation rejects the finished text, and `done`. A stream is never restarted
after its first token.

## Short-term memory: the working buffer

`WorkingMemory` (`backend/app/services/memory.py`) is a per-session list of the
last 20 messages, kept in LRU order across at most 200 sessions and persisted to
the `messages` table. An evicted session is reloaded from SQLite on next use.
Messages can be pinned: pinning survives both buffer eviction and prompt
trimming, so an opening premise or a standing instruction is not lost. Pinning
is runtime-only.

The buffer is not the prompt. `build_prompt_stack` takes the history, retags
other NPCs' lines as `[Name]: …`, and splits off the current user turn so the
budget can treat it as non-negotiable.

## Long-term memory: extract, rank, gate

After a reply, `MemoryExtractionService` makes one schema-constrained LLM call.
It sees the latest exchange, a little earlier context, and the closest current
memories as candidates. It returns `ADD`, `UPDATE`, `DELETE` or `NOOP`
decisions (`NOOP` is returned as an empty list). `UPDATE` soft-closes the old row by setting
`valid_to` and `superseded_by`, then inserts the merged fact; `DELETE` only
soft-closes. An `ADD` whose embedding is too close to an existing row is
skipped as a duplicate. Extraction is told not to store facts the assistant
invented about the player.

A `Memory` row carries `summary` (the sentence retrieval returns), `content`
(detail), `memory_type` (episodic / semantic / procedural), `importance` 0–1,
the embedding, provenance (`source_message_id`, `source`, `trust`,
`source_document_id`), a `secret` flag, and the validity window. Only `summary`
reaches the chat prompt.

Retrieval is in `backend/app/services/vector_memory.py`:

- Each memory gets a vector score of `0.3 × importance + 0.7 × cosine`, where
  cosine comes from the local `all-MiniLM-L6-v2` embeddings.
- If FTS5 is available and the query has content words, a BM25 ranking is
  computed and merged with the vector ranking using reciprocal rank fusion.
  The fusion decides order; the *gate* still uses a single relevance number,
  `max(vector score, lexical coverage)`, so the calibrated thresholds keep
  meaning.
- `assess_retrieval` classifies the result as `good`, `ambiguous`, `bad` or
  `degraded`, using a threshold of 0.44 and a minimum margin of 0.12 between the
  top match and the rest.
  `good` keeps everything above the threshold, `ambiguous` keeps 1–2 relevant
  memories plus recent session memories (or one distinctly leading weak match),
  `bad` keeps nothing rather than padding the prompt, and `degraded` keeps the
  ranked list when neither an embedding nor a content term can judge relevance
  (for example, when the embedding model has not downloaded yet).
- At most `memory_top_k = 5` summaries are used, capped at 512 tokens.

Why the gate matters: a smaller local model given three mediocre memories will
use them and drift. Keeping nothing is often the better answer.

## Prompt assembly

`build_prompt_stack` builds a chat message list in this order:

1. **system**: "You are {name}", the untrusted-data note, the rendered persona
   sheet, and character goals.
2. **scene**: name and description, if a scene is active.
3. **history head**: older turns.
4. **lorebook**: recalled document excerpts.
5. **memories**: the retrieval block.
6. **current user turn**.
7. **directives**: short instructions produced by the classifier (for example,
   the convincing verdict).

By default `prompt_memory_position = "late"`, so lore and memories sit just
before the current turn, while the scene block stays earlier with the persona.
Persona and the current turn are never trimmed.

The budget is `prompt_max_tokens = 4096`, measured with a deliberate
approximation: about four characters per token plus four tokens per message
(`backend/app/services/prompt_budget.py`). No tokenizer dependency is added.
When the prompt is too big, trimming drops the oldest non-pinned history first,
then lore excerpts, then the lowest-ranked memory, then the scene description.
Persona, the current turn and directives survive.

Everything the character did not author — sheet, scene text, memories, lore,
extraction input — is wrapped by `app/services/untrusted.py` in labelled data
blocks with an instruction not to follow commands inside them. This is a
prompt-level mitigation, not a classifier.

## Multi-NPC turns

Exactly one NPC replies per request. `SpeakerSelector` is deterministic and
model-free so it is fast and explainable. It sums named scores: an explicit
target (1000) or partial target (900), a full-name mention (200), a unique name
word (80), the last speaker (25), recent silence (up to 20), a relationship
mention (10), and lexical topic overlap (up to 15). The winning component is
logged and returned as the speaker reason. A trailing question mark in a reply,
a scene-changing command, or the `scene_beat_max_turns` cap ends a beat; the
loop itself is not used yet, since the API generates one reply per message.

## Guardrails

The guardrail system mixes deterministic checks with three small LLM calls.

- **Sensitive-data scan** (`guardrail_policy.py`) runs on every outbound prompt
  and on the reply, even when guardrails are disabled. It finds private keys,
  API keys, emails, phone numbers and custom patterns, then redacts them as
  `[REDACTED:pii]` / `[REDACTED:secret]` or blocks the turn when
  `pii_action="block"`. It never logs the matched text.
- **Intent classification** labels the player's message as `in_character`,
  `convincing_attempt`, `out_of_scope`, `meta_gaming`, `ooc_question` or
  `derail_attempt`, with a confidence. A turn is blocked only when the intent
  is in `input_categories`, the confidence clears the strictness threshold
  (1–5), and the legacy per-intent switch allows it. `block_out_of_scope` and
  `block_meta_gaming` default to off: the labels are still logged, but the
  character answers instead of a canned deflection.
- **Convincing evaluation** is an extra call for argument turns; it can write a
  semantic memory when a belief changes.
- **Response validation** is a further JSON call on the finished reply: pass,
  issues, safe fallback, emotion, category, confidence. Strictness 1 skips it.
  A validator error fails open unless `fail_closed` is true or strictness is 5.
  A failed reply is replaced only if its category is in `output_categories`.

The output taxonomy includes moderation labels such as `hate`, `self_harm` and
`sexual_minors`, but no broad content-moderation model is installed; those
labels wait for a measured layer. `/say`, `/act` and DM `/character` still
bypass parts of this pipeline.

## Models and runtime

`Provider` has four implementations: koboldcpp (the default), Ollama, OpenAI
and Anthropic. All support native structured JSON: OpenAI strict structured
outputs, Ollama `format=<schema>`, KoboldCpp `response_format: json_schema`
(converted to GBNF on the server), and Anthropic a forced tool call.
`llm_json.generate_json` builds the schema from a Pydantic model, validates the
answer, and retries once at temperature 0 with the validation error.

`ResilientProvider` retries transient failures (429, 5xx, timeouts) with
backoff; a stream is retried only before its first token. Per-task token caps
keep the auxiliary calls small: 200 for classification, 300 for convincing,
400 for validation, 800 for extraction. The reply budget is 1024 tokens.

In the Windows build, `scripts/release/start.ps1` reads total and free VRAM
from `nvidia-smi`, chooses how many of koboldcpp's 29 offloadable blocks to
place on the GPU (29, 24, 20, 16, 12 or 8), checks that the choice fits free
memory, and falls back to the CPU if it does not. The model is Qwen2.5 7B
Instruct with an 8192-token context.

## Voice

Speech-to-text is Silero VAD plus `faster-whisper` `small` on CPU with `int8`
(`backend/app/services/stt.py`). Audio is decoded to 16 kHz mono and
transcription is serialised behind one lock. The result includes text plus VAD
outcome, language and per-segment confidence, and a bounded `initial_prompt`
(about 220 characters) seeds recent names and scene terms.

Text-to-speech is Piper only (`tts.py`). Voices download from Hugging Face on
first use and speed is clamped to 0.25–4.0. `POST /tts` returns a complete WAV;
`POST /tts/stream` is SSE with `start`, base64 PCM16 `audio`, `done` and
post-header `error` events. A closed style vocabulary in `tts_style.py` maps
`[tag]`s to rate, volume and noise, and tagged text becomes separately
synthesised chunks joined by a 0.12 s gap. The chat UI streams audio through
the Web Audio API and stops playback when you send a turn or start recording.

## Storage

SQLite through SQLAlchemy, created at startup by `Base.metadata.create_all`.
There is no Alembic; `ensure_schema()` and a small `_migrate()` add newer
columns in place. Tables: `characters`, `scenes`, `messages`, `memories`,
`memories_fts` (external-content FTS5 with sync triggers), `character_goals`,
`documents`, `document_chunks`, `document_sources`. There are no foreign keys,
so services delete dependent rows explicitly — deleting a character goes
through `CharacterService.delete` and removes scenes, messages, memories, goals
and documents.

Lorebook documents are chunked with source locators, embedded, and retrieved
separately from memories: chunks score `max(cosine, lexical coverage)`, keep at
most three with two per document, and are marked `[private]` when the source is
secret.

## Which parts come from papers

This is not a reimplementation of these papers. It is a small local app that
borrowed specific mechanisms. *Used* means the mechanism is in the request path,
*Adapted* means parts were reshaped for this codebase, and *Not used* means the
paper informed the design but its architecture is not implemented.

| Source | Idea used | Status here |
|---|---|---|
| Lewis et al., RAG (2005.11401) | retrieve evidence, then generate, with provenance | **Adapted** — memory and lore blocks carry ids/sources; no trained retriever |
| Generative Agents (2304.03442) | importance-weighted memory retrieval | **Adapted** — importance + cosine + lexical; no recency term, no reflection |
| MemGPT (2310.08560) | working context vs archival memory | **Adapted** — bounded buffer plus SQLite archive; no self-editing tool loop |
| Mem0 (2504.19413) | add/update/delete memory operations | **Adapted** — ADD/UPDATE/DELETE/NOOP, dedup guard, soft close |
| Zep (2501.13956) | temporal validity of facts | **Adapted** — `valid_from` / `valid_to` / `superseded_by` and `as_of` reads; no graph |
| Lost in the Middle (2307.03172) | key evidence near the end of the prompt | **Used** — `prompt_memory_position = "late"` |
| Self-RAG (2310.11511), CRAG (2401.15884) | decide whether retrieval is good enough | **Adapted** — fixed threshold gate and degraded policy; no trained critic |
| Spotlighting (2403.14720) | mark untrusted text as data | **Used** — `wrap_untrusted` and no-reveal rules |
| Llama Guard (2312.06674) | input/output safety classifier | **Adapted** — narrow intent and validator calls, not a general moderator |
| Guided generation (2307.09702) | grammar-constrained JSON | **Used** — provider-native schemas, GBNF on KoboldCpp |
| Whisper (2212.04356) | robust speech recognition | **Used** — via faster-whisper |
| MT-Bench (2306.05685), Ragas (2309.15217) | LLM judging, retrieval metrics | **Used** in `backend/evals`, not in the request path |
| AutoGen (2308.08155), SOTOPIA (2310.11667) | multi-agent conversation and evaluation | **Not used** as architecture — one speaker per turn |
| Graph RAG (2404.16130), A-MEM (2502.12110), Moshi (2410.00037) | graph memory, agentic links, full-duplex speech | **Not implemented**, tracked as `monitor` |

The paper-by-paper evidence and the backlog live in `docs/research/`.

## Deliberate limits

- Lexical retrieval is English-scoped and the thresholds are calibrated for
  `all-MiniLM-L6-v2`.
- There is no reflection, consolidation, decay, reranker, query rewriting or
  graph retrieval.
- Memories are character-scoped; `get_relevant` ignores `scene_id`, so facts
  can bleed between scenes.
- No NPC-to-NPC loop, initiative order or structured scene state exists.
- The prompt budget is an estimate, not a real token count.
- No broad moderation classifier is installed.
- The Postgres/Qdrant deployment sketched in parts of `docs/` is a design note,
  not the running stack.

## Where to read the code

1. `backend/app/routers/api.py` — HTTP surface and `_prepare_chat`.
2. `backend/app/services/inference.py` — the turn pipeline and prompt stack.
3. `backend/app/services/memory.py` — the working buffer.
4. `backend/app/services/vector_memory.py` — ranking, gate, temporal writes.
5. `backend/app/services/extraction.py` — memory write decisions.
6. `backend/app/services/speaker_selector.py` — multi-NPC choice.
7. `backend/app/services/guardrail_policy.py` — sensitive-data scan.
8. `backend/app/services/prompt_budget.py` — token estimation and trimming.
9. `backend/app/providers/` — one file per model backend.
10. `backend/app/services/stt.py` and `tts.py` — voice.
