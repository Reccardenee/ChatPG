# Implementation map for paper-to-code mapping

This map records the live code paths that the 25 deep reads are evaluated
against. It is a snapshot of the code at the time of the research pass, not a
design proposal. Paths are relative to the repository root.

## Request path

`POST /chat` → `api.chat` (`backend/app/routers/api.py`) → `_prepare_chat` →
`inference.respond` (`backend/app/services/inference.py`) → `_plan_reply` →
`chat_with_character` → `_begin_turn` (guardrail classification and prompt
build) → `build_prompt_stack` → `provider.generate` → `_complete_turn`
(response validation) → `working_memory.add_message`. Memory extraction runs as a
background task after the reply, with its own `SessionLocal` and the persisted
assistant message id as `source_message_id`.

`POST /chat/stream` uses `inference.stream_respond` and emits `meta`, `token`,
optional `replace`, and `done` events.

## Memory

| Item | Location | Current behavior |
|---|---|---|
| `Memory` model | `backend/app/models/memory.py` | `character_id`, `session_id`, `scene_id`, `memory_type`, `importance`, `summary`, `content`, JSON-text `embedding`, plus `valid_from`, `valid_to`, `superseded_by`, `source_message_id`, `source_document_id`, `source`, `trust`, `secret` |
| `VectorMemoryStore` | `backend/app/services/vector_memory.py` | `add_memory`, `find_duplicate`, `get_write_candidates`, `replace_memory`, `supersede_memory`, validity-aware `get_memories`/`get_relevant`/`get_relevant_scored`/`get_relevant_detailed`/`count`, hybrid `_rank_all`, `assess_retrieval`, `retrieve_for_prompt`, `get_session_memories`, CRUD |
| `lexical` helpers | `backend/app/services/lexical.py` | English tokenization/stopwords, proper-name detection, bidirectional prefix matching, IDF query coverage, safe FTS5 queries, BM25 candidate search |
| `MemoryExtractionService` | `backend/app/services/extraction.py` | One JSON LLM call per exchange; candidate memories are in the prompt; model returns ADD/UPDATE/DELETE/NOOP; UPDATE/DELETE soft-close a target; dedup is only an ADD guard |
| `WorkingMemory` | `backend/app/services/memory.py` | In-process bounded list of 20 messages per session (oldest unpinned evicted first; `pinned` flag), LRU over 200 sessions, mirrored to `messages` |
| `EmbeddingService` | `backend/app/services/embeddings.py` | `all-MiniLM-L6-v2`, normalized embeddings, dot-product similarity |
| Context assembly | `inference.build_prompt_stack` | Gate-selected memories (top-k candidates; weak matches dropped, capped by `memory_max_tokens`) immediately before the current user turn, after scene and history; each line carries memory id plus source/trust/document provenance, and `secret` memories are marked `[private]` with a no-reveal instruction. Separately retrieved lorebook chunks form their own untrusted block, capped by `document_max_tokens`; `prompt_max_tokens` trims oldest non-pinned history first, then lore, then memories |

Key seams and limits:

- `VectorMemoryStore._rank_all` loads every memory for a character and computes
  both the vector score (`importance * 0.3 + cosine * 0.7`) and IDF-weighted
  lexical coverage in Python. FTS5 supplies the BM25 candidate order; RRF merges
  the two orders. There is no ANN index, recency term, session/scene filter, or
  retrieval-side token budget; the prompt layer caps the memory block at
  `memory_max_tokens`. `get_write_candidates` reuses the same ranking but
  deliberately does not apply the prompt gate threshold.
- Lexical retrieval is English-scoped (English stopwords/question words and
  English golden sets). The tokenizer preserves accented and non-Latin words but
  no multilingual tuning is claimed.
- `MemoryExtractionService.extract` sees only the latest exchange, optional
  short context, and the top `memory_candidate_k` current memories. It conditions
  on race, class, and alignment only.
- There is no consolidation, reflection, or decay/forgetting. Contradictions are
  handled at write time with soft-close validity metadata (`valid_to`,
  `superseded_by`); current reads filter `valid_to IS NULL` and `as_of` reads can
  see earlier facts. `summary` reaches the chat prompt; `content` does not.
  Memory-type-aware retrieval is still absent.
- `run_memory_extraction` correctly opens its own `SessionLocal`; `add_memory`
  silently skips persistence when `db=None`.

## Retrieval and RAG

- Two retrieval corpora exist: `memories` (one extracted fact per row) and
  character-owned `document_chunks` (lorebook excerpts). `DocumentService`
  extracts `.txt`/`.md`/text PDFs, chunks them with locators, embeds them, and
  records a `document_sources` origin row. `Memory.source_document_id` remains
  available for facts that cite a document, but document chunks are not copied
  into `memories`.
- Query path: raw user message → `vector_memory.retrieve_for_prompt(character_id,
  query, session_id, top_k, threshold, good_margin, db)` in
  `build_prompt_stack` → gate-selected summary bullets, capped by
  `memory_max_tokens`, placed immediately before the current user turn. `good`
  keeps thresholded candidates; `ambiguous` keeps 1–2 plus recent session
  memories (or a single distinctly leading weak match); `bad` keeps none;
  `degraded` keeps the importance-ranked top-k when neither an embedding nor a
  content-term match can judge relevance.
- Lorebook path: `DocumentService.retrieve_for_prompt(character_id, query)` scores
  chunks by `max(cosine, lexical_coverage)`, drops anything below
  `document_relevance_threshold`, keeps at most `document_top_k` with two chunks
  per document, and returns title/source/locator/chunk provenance plus the
  document's `secret` flag. The prompt block is wrapped as untrusted data;
  secret excerpts are marked `[private]` with a no-quote instruction. No query
  means no lorebook retrieval. There is no FTS5 index for chunks and no
  document golden set yet.
- Hybrid retrieval is FTS5/BM25 + cosine merged with reciprocal rank fusion
  (`MEMORY_HYBRID_ENABLED=true` by default). Gate relevance is
  `max(vector_score, lexical_coverage)`; the P0-3 thresholds remain vector-
  calibrated, while lexical coverage is squared to punish partial matches.
  `MEMORY_HYBRID_ENABLED=false` restores vector-only ranking.
- Character import (`backend/app/importers/`) parses PDF/JSON/YAML/Markdown into
  `ImportResult` (`name`, `race`, `character_class`, `alignment`, `personality`,
  `errors`). It is not a knowledge-base ingestion path.
- No chunker, reranker, query rewriting, graph retrieval, or source spans exists.
  A fixed-threshold relevance gate classifies each query as good/ambiguous/bad
  (or degraded when no relevance signal is available); the thresholds are
  calibrated for `all-MiniLM-L6-v2`, not learned.

## Character and persona

- `Character` (`backend/app/models/character.py`) stores `name`, `race`,
  `character_class`, `alignment`, JSON `personality`, JSON `scope`, JSON
  `guardrails_config`, `voice_preset`, `voice_speed`, `voice_style`.
- `build_prompt_stack` calls `render_persona` (`app/services/persona.py`),
  which splits the free-form `personality` JSON into labelled blocks: identity
  and description, traits, values/beliefs, goal, speech style, what to avoid,
  relationships, and up to five style examples marked "style reference only".
  Unknown keys are preserved under "Other persona details". `scope_context`
  supplies the world; `scope.knows` and `scope.does_not_know` become separate
  knowledge-boundary lines. The whole sheet stays inside the untrusted block.
  The prompt then adds the other-characters block, scene, history, the late
  memory block, the current user turn, and directives.
- The optional persona keys (`values`, `beliefs`, `goal`/`goals`,
  `voice`/`speech`, `avoid`, `relationships`, `style_examples`) live inside the
  existing `personality` JSON, so no migration or schema change is needed.
  JSON/YAML imports preserve them; the character editor exposes traits,
  description and speech directly, and the remaining keys through the advanced
  JSON editor.
- `CharacterGoal` (`backend/app/models/goal.py`) stores structured goals:
  `scene_id` null means persistent, otherwise the goal is scene-local.
  `GoalService` (`app/services/goal.py`) validates scene participation, filters
  by scope, and orders active goals for the prompt. `build_prompt_stack` adds
  them as an untrusted `character goals` block after the persona sheet; private
  goals add a no-reveal instruction. Deleting a character or scene removes the
  goals that can no longer apply.
- `IntentClassifier` and `ResponseValidator` are runtime LLM checks, not
  offline metrics. `ConvincingEngine` can write a semantic memory when a belief
  changes.
- No trait weights, generated style exemplars, relationship graph, persona
  version history, or persona-consistency score exists.

## Multi-NPC orchestration

- `api._prepare_chat` builds `[requested_character] + scene_participants` and
  passes them to `inference.respond`.
- `SpeakerSelector.decide_detailed` (`backend/app/services/speaker_selector.py`)
  scores explicit target, full-name mention, unique name-word mention, last
  speaker, recent silence, relationship mention and lexical topic relevance.
  `decide` is the character-only wrapper. Both log the candidate scores and the
  winning reason; `ChatResult.speaker_reason` carries it to callers.
- Exactly one NPC replies per request. `build_prompt_stack` lists other
  characters and `_history_for` retags other speakers as `[Name]: ...`.
- `Scene` (`backend/app/models/scene.py`) stores only name, description,
  status, owner, and `character_ids`. `SceneService` enforces one active scene
  per owner and cleans references on delete.
- `app/services/scene_beat.py` is the deterministic stop rule for a scene beat:
  a scene-changing command, a reply ending in a question, or the
  `scene_beat_max_turns` cap. `/scene set` returns a scene-change termination
  reason; `respond`, `stream_respond` and `chat_with_character` accept an
  optional shared `SceneBeat` for a bounded NPC-to-NPC loop. There is still
  no NPC-to-NPC turn loop, initiative scheduler, private knowledge, presence,
  location, or structured scene state. `get_relevant` ignores `scene_id`, so
  memories bleed across scenes.
- `build_prompt_stack` renders an optional `personality.goal`/`goals` line and
  structured `character_goals`: active goals as an untrusted block, scene-local
  first, with scope/priority markers; private goals add a no-reveal
  instruction. Memories marked `secret` are labelled `[private]` for their owner
  only, because retrieval is character-scoped.

## Guardrails

- `GuardrailsConfig` (`backend/app/schemas/guardrails.py`) includes `enabled`,
  `ooc_allowed`, `block_out_of_scope`, `block_meta_gaming`,
  `convincing_enabled`, `convincing_difficulty`, `strictness` 1–5,
  `fail_closed`, `input_categories`, `output_categories`, `pii_action`,
  `custom_patterns`, `dm_override`, `log_violations`, `custom_scope_rules`.
- `IntentClassifier.classify` sends the user message in one schema-constrained
  JSON LLM call over six intents (`IntentResult`, with a retry on validation
  failure). `_begin_turn` blocks only when the intent is listed in
  `input_categories`, the turn clears the strictness threshold, and the legacy
  per-intent boolean allows it.
- `ResponseValidator.validate` is a second schema-constrained JSON LLM call on
  the reply; it returns `passed`, `safe_fallback`, `emotion`, `category` and
  `confidence`. Strictness 1 skips it. A validator error fails open unless
  `fail_closed` is true or strictness is 5. A failed reply is replaced only
  when its category is listed in `output_categories`.
- `ConvincingEngine.evaluate` is a third JSON LLM call for convincing attempts
  and can write a belief memory.
- `app/services/guardrail_policy.py` runs a local, model-free scan over every
  outbound classifier/convincing/reply/validator/extraction prompt and over the
  NPC reply. It covers private keys, API keys, emails, phone numbers and
  configured `custom_patterns`; findings are redacted as `[REDACTED:pii]` /
  `[REDACTED:secret]`, or the turn is blocked when `pii_action="block"`. The
  scan runs even when guardrails are disabled. Violation logs carry category,
  `GUARDRAIL_VERSION`, confidence, action and rule name, never the matched text.
- No broad content-moderation classifier exists. The P1-3 untrusted boundary
  (`app/services/untrusted.py`) wraps character sheets, scene text, memories,
  and extraction inputs in labelled data blocks and flags instruction-like
  text, but it is a prompt-level mitigation, not a classifier. The output
  taxonomy includes `hate`, `self_harm` and `sexual_minors`, but those labels
  are not acted on until a roleplay-aware layer is measured. `/say`, `/act`,
  and DM `/character` still bypass parts of the pipeline.

## Evaluation

- `backend/tests/conftest.py` provides `FakeProvider`, deterministic 64-dim
  embeddings, and an isolated SQLite database. Unit and integration tests
  assert pipeline order and prompt/API shape.
- `backend/evals/` provides an offline harness: dataset validation, retrieval
  metrics (recall@5, MRR, nDCG@5), the retrieval gate calibration report,
  roleplay rubric scoring, deterministic phrase checks, order-swapped pair
  judging, a scripted contradiction/write-policy suite, and a 20-case
  intent-classifier suite that measures JSON schema reliability per provider.
  Reports go to `.research/evals/`, which is gitignored. It is not part of the
  default pytest job. Every report has a versioned `run` metadata block
  (provider/model/prompt hash and dataset hash) and a `checks` block; tracked
  floors live in `backend/evals/thresholds.json` and `--check` turns a failed
  gate into exit code 1.
- Playwright specs in `frontend/e2e/specs/` stub `**/api/chat/stream` with
  synthetic SSE, so E2E does not exercise a real model.
- Live roleplay and judge-calibration baselines are recorded in
  `backend/evals/README.md` (KoboldCpp + Qwen 2.5 7B Instruct). They are
  model-specific and do not run in CI.

## Voice

- `STTService` (`backend/app/services/stt.py`) uses Silero VAD and
  `faster-whisper` (`small`, CPU, `int8`), decodes via PyAV to 16 kHz mono, and
  serializes transcription behind one lock. `transcribe_detailed` returns the
  text plus duration, speech duration, VAD outcome, language and per-segment
  `avg_logprob`, `no_speech_prob` and `compression_ratio`; `transcribe` keeps
  the old text-only contract.
- `TTSService` (`backend/app/services/tts.py`) is Piper-only, downloads voices
  from Hugging Face, and clamps speed to 0.25–4.0. `synthesize` returns a
  complete WAV; `stream` yields Piper's sentence chunks as they are produced.
  `float_to_pcm16` converts clipped floats to little-endian PCM16.
- `app/services/stt_prompt.py` builds a bounded Whisper `initial_prompt` from
  the selected character, scene participants/name/description and capitalized
  non-stopword terms in the last eight session messages. A context lookup
  failure logs a warning and falls back to no prompt.
- `app/services/tts_style.py` owns the closed style vocabulary, aliases and the
  `[tag]` parser. `TTSService` applies a request-level style and splits tagged
  text into separately configured Piper syntheses joined by a 0.12 s gap.
- `backend/app/routers/voice.py` exposes `POST /tts`, `POST /tts/stream`,
  `POST /stt`, and `GET /voices`. `/tts/stream` is SSE with `start` (`voice`,
  `style`), `audio` (base64 PCM16 plus sample rate), `done`, and post-header
  `error` events.
  `/stt` accepts optional multipart `character_id`, `scene_id` and `session_id`
  fields and returns `text` plus the metadata above. There is no provider
  abstraction, voice cloning, SSML, pitch control, diarization, or audio cache;
  style presets only adjust Piper rate, volume and noise.
- The chat **Read aloud** action streams PCM into the Web Audio API, scheduling
  sentence chunks back-to-back; sending a turn or starting a recording stops
  playback (barge-in). The character editor still uses the full-WAV `/tts`
  preview.
- `backend/evals/voice.py` and `evals/wer.py` provide an external-manifest WER
  and name-error harness (`python -m evals run voice`). The corpus itself lives
  under gitignored `.research/voice/`; LibriSpeech dev-clean is only a public
  read-speech proxy because no human roleplay recordings exist in the repo.
  `backend/evals/voice_latency.py` records first-chunk vs full-blob synthesis
  time (`python -m evals run voice-latency`); it is a benchmark, not a
  regression gate.

## Runtime and inference

- `Provider` (`backend/app/providers/base.py`) exposes `generate`, a default
  non-incremental `stream`, and `health`. Implementations: `koboldcpp`,
  `ollama`, `openai`, `anthropic`.
- `Provider.generate` also accepts `response_schema`/`schema_name`: OpenAI uses
  strict structured outputs, Ollama uses `format=<schema>`, KoboldCpp uses
  `response_format: json_schema` (converted to GBNF server-side), and Anthropic
  uses a forced tool call.
- `get_provider` supports `model` and `base_url`; `ChatRequest.model` is
  forwarded to it, while `base_url` stays server-side. Per-request model
  selection is reachable from `/chat` and `/chat/stream`.
- `ResilientProvider` (`backend/app/providers/resilient.py`) wraps every
  provider built by `get_provider` when `llm_retries>0`. It retries transient
  `ProviderError`s (`transient_for_status`: 408/425/429/5xx and connection or
  timeout errors) with backoff, and retries a stream only before its first
  token. Auth/400 errors carry `transient=False` and fail immediately.
- Each provider records successful-call usage in `ProviderUsage`: exact
  `prompt_tokens`/`completion_tokens` when the backend reports them (OpenAI
  `usage`, Ollama `prompt_eval_count`/`eval_count`, Anthropic
  `input_tokens`/`output_tokens`, KoboldCpp OpenAI-compatible `usage`), with the
  char/4 estimate filling missing values. `ChatResponse.usage` is the sum for
  the request; `source` is `provider`, `estimated`, or `mixed`.
- `_prepare_chat` builds an optional fallback chain from
  `LLM_FALLBACK_PROVIDERS`, only when the request names neither `provider` nor
  `model`. `respond`/`stream_respond` try the chain for reply generation, report
  `provider`/`model`/`fallback_used`, and a stream never restarts after a token.
- `llm_json.generate_json` emits a self-contained schema from the caller's
  Pydantic model, validates with `parse_model_detailed`, retries once at
  temperature 0 with the validation error, and records calls/retries/final
  failures per task and provider. There is no grammar/GBNF authored by the app,
  logit bias, stop sequence, seed, or logprobs.
- `Settings` defaults: `llm_max_tokens=1024`, `llm_temperature=0.8`,
  `llm_timeout=120`, `llm_provider=koboldcpp`, `llm_retries=1`,
  `llm_retry_backoff=0.5`, `llm_fallback_providers=""` (disabled). There is no
  tokenizer or context-window truncation for replies; prompt assembly keeps its
  own char/4 budget.
- Per-call caps: classification 200, convincing 300, validation 400, extraction
  800 tokens. Streaming has no `json_mode`; validation runs only after the full
  stream and can emit a `replace` event.

## Database and API surface

SQLite via SQLAlchemy, `Base.metadata.create_all` at startup, no Alembic.
`ensure_schema()` adds the P0-4/P1-3/P1-7 memory columns (`valid_from`,
`valid_to`, `superseded_by`, `source_message_id`, `source`, `trust`,
`source_document_id`, `secret`) to an existing `memories` table and the `secret`
column to an existing `documents` table, creates or rebuilds the
external-content `memories_fts` table and its sync triggers, and is idempotent
across restarts. A SQLite build without FTS5 degrades to vector-only retrieval.
Tables: `characters`, `scenes`, `messages`, `memories`, `memories_fts`,
`character_goals`, `documents`, `document_chunks`, `document_sources` (plus an orphaned `sessions`
model that is not imported). No foreign keys link messages, memories, documents,
or scenes to characters; cascade cleanup is manual in the services. Document
ingestion, retrieval, and API details are in `docs/03_DATA/LOREBOOK.md`.

Routers: only `backend/app/routers/api.py` and `voice.py`, mounted unprefixed.
Frontend API hooks live in `frontend/src/lib/api/`; query keys are centralized
in `keys.ts`. New pages must be registered in `frontend/src/route-tree.tsx`.
Current routes: dashboard, characters, chat, scenes, memories, and
`/documents` (Lorebook: paste/upload, chunk preview, detail, delete).
