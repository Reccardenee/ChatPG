# Offline evals

Small, deterministic regression harness for ChatPG / ARE. It is deliberately
outside the request path: nothing in `backend/app/` imports `evals/`, and the
suite is not part of the default pytest job.

The goal is to make a prompt, memory, or retrieval change falsifiable before it
ships. It is not a benchmark, a leaderboard, or training data.

## Layout

| Path | Purpose |
|---|---|
| `datasets/retrieval.json` | 4 characters, 40 memories, 28 labeled queries, 2 negatives |
| `datasets/roleplay.jsonl` | 26 synthetic turns across memory/unknown/style/continuity/engagement |
| `datasets/roleplay_pairs.jsonl` | 30 A/B replies with human labels for judge calibration |
| `datasets/contradictions.jsonl` | 4 scripted ADD/UPDATE/DELETE/NOOP write-policy cases |
| `datasets/classifier.jsonl` | 28 labeled intent cases across six classes and four characters |
| `metrics.py` | Pure `recall@k`, `MRR`, `nDCG@k` |
| `wer.py` | Pure word error rate and labeled-name recovery |
| `voice.py` | Voice manifest runner (WER, name errors, VAD, latency) |
| `librispeech_manifest.py` | Builds a name-labeled LibriSpeech proxy manifest |
| `store.py` | Isolated eval SQLite database and fixtures |
| `runner.py` | Retrieval, contradiction/write-policy, classifier, roleplay generation, and judge calibration runners |
| `judge.py` | Provider-agnostic rubric and order-swapped pairwise judge |
| `analysis.py` | Reply length and dialogue/action features |
| `gates.py` | Regression checks against `thresholds.json`, `--check` exit handling |
| `thresholds.json` | Versioned per-suite floors, pinned to the recorded baselines |
| `cli.py` | `python -m evals validate\|run\|judge` |

Datasets are synthetic and tracked in git. Do not put real session text,
secrets, or API keys in them.

## Run it

Run every command from `backend/`, because `app` imports resolve from there.

```powershell
# Validate dataset shape, ids, references and tag coverage. No model calls.
.venv\Scripts\python.exe -m evals validate

# Retrieval: real embeddings (production model).
.venv\Scripts\python.exe -m evals run retrieval

# Retrieval smoke test without loading sentence-transformers.
.venv\Scripts\python.exe -m evals run retrieval --embedding fake

# Memory write policy: scripted decisions through the real extraction service.
.venv\Scripts\python.exe -m evals run contradictions

# Same without loading sentence-transformers.
.venv\Scripts\python.exe -m evals run contradictions --embedding fake

# Live write decisions from a generation model (measures extraction quality).
.venv\Scripts\python.exe -m evals run contradictions --live `
  --provider ollama --model qwen2.5:7b

# Intent classifier: JSON-schema reliability plus six-way accuracy.
.venv\Scripts\python.exe -m evals run classifier `
  --provider koboldcpp --model koboldcpp/Qwen2.5-7B-Instruct-Q4_K_M

# Roleplay generation plus rubric scoring with a local provider.
.venv\Scripts\python.exe -m evals run roleplay --provider ollama --model qwen2.5:7b `
  --judge-provider ollama --judge-model qwen2.5:14b

# Generation only; useful when no judge model is available.
.venv\Scripts\python.exe -m evals run roleplay --provider koboldcpp --no-judge

# Pairwise judge calibration against the 30 human labels.
.venv\Scripts\python.exe -m evals judge --judge-provider ollama --judge-model qwen2.5:14b

# Voice: WER and proper-name recovery against a local JSONL manifest.
.venv\Scripts\python.exe -m evals run voice `
  --manifest ..\.research\voice\manifest.jsonl --whisper-models small,base

# Optional: build the LibriSpeech proxy manifest after extracting dev-clean.
.venv\Scripts\python.exe -m evals.librispeech_manifest `
  --root ..\.research\voice\librispeech\LibriSpeech\dev-clean `
  --out ..\.research\voice\manifest.jsonl

# Compare two saved reply files directly.
.venv\Scripts\python.exe -m evals judge --a run-a-replies.jsonl --b run-b-replies.jsonl `
  --judge-provider ollama --judge-model qwen2.5:14b

# Gate the run against tracked floors; exit code 1 when a check fails.
.venv\Scripts\python.exe -m evals run retrieval --check
.venv\Scripts\python.exe -m evals run all --check --provider ollama --model qwen2.5:7b
```

`--check` is opt-in so an exploratory run does not fail just because it used a
different model. It prints each report's gate and returns 1 on a failed check; a
skipped gate (for example fake embeddings, unlabeled judge pairs, or a
`--limit` subset) returns 0. Every report records the gate either way.

Useful flags: `--limit N` for a smoke run, `--out DIR` and `--db PATH` to keep a
comparison separate, `--temperature 0.0` (default) for reproducible generation,
and `--retrieval-mode hybrid|vector` to A/B reciprocal-rank fusion against the
pre-P1-7 cosine-only ranking. Reports default to `.research/evals/`, which is
gitignored. Each suite drops and recreates its eval tables at start, so do not
run two eval processes against the same `--db` at the same time (especially with
different embedding modes).

The judge defaults to the same provider and model as the chat model. That is
convenient but it is self-judging; the report prints a warning when it happens.
For higher-confidence comparisons, pass a **different** `--judge-model`, even on
the same local provider.

## Prompt assembly comparisons

Roleplay reports record the prompt budget and memory placement. To compare the
P0-2 variants without editing code, set the environment before a run:

```powershell
# Old placement: memory right after the persona.
$env:PROMPT_MEMORY_POSITION="early"

# Late placement as user content instead of a system message.
$env:PROMPT_MEMORY_POSITION="late"; $env:PROMPT_MEMORY_ROLE="user"

# Tighter budget for a stress run.
$env:PROMPT_MAX_TOKENS="2048"; $env:MEMORY_MAX_TOKENS="256"
```

Remove the variable (`Remove-Item Env:PROMPT_MEMORY_POSITION`) or open a fresh
shell before the next run. Use separate `--out` directories so reports do not mix.

## Retrieval gate and hybrid ranking

Retrieval has two layers. Ranking is reciprocal rank fusion (RRF) of the vector
order and the SQLite FTS5/BM25 order when `MEMORY_HYBRID_ENABLED=true`
(the default). The gate then judges a candidate by its **gate relevance**, which
is `max(vector_score, lexical_coverage)`: the familiar
`0.3 * importance + 0.7 * cosine`, or an IDF-weighted query-coverage score
squared to punish partial matches. `MEMORY_RRF_K`, `MEMORY_VECTOR_WEIGHT`,
`MEMORY_LEXICAL_WEIGHT` and `MEMORY_NAME_WEIGHT` tune the fusion.

The chat path classifies each turn's candidate set before injecting memories:

- `good`: top-1 at or above `MEMORY_RELEVANCE_THRESHOLD` and a margin of at
  least `MEMORY_GOOD_MARGIN`; keep every candidate above the threshold.
- `ambiguous`: one or more candidates pass, but the margin is small; keep the
  best 1–2 plus up to two recent session memories. If no candidate passes but
  one is distinctly ahead of the rest, keep that single weak leader.
- `bad`: no candidate passes; keep no long-term memories.
- `degraded`: neither an embedding nor a content-term match can judge relevance;
  keep the importance-ranked top-k.

The retrieval report prints this table and each query's policy. The defaults are
calibrated on `datasets/retrieval.json` with `all-MiniLM-L6-v2`: 26 of 28
positive queries are `good`, two near-tie positives are `ambiguous` (both still
rank the correct memory first), and both negative queries are `bad`. Gate scores
are still calibrated for the vector formula, so a strong lexical match can enter
the prompt even when its cosine is below the threshold. Re-run the retrieval
eval after changing the embedding model, the scoring formula, or any threshold.

```powershell
# Production default: hybrid.
.venv\Scripts\python.exe -m evals run retrieval

# Pre-P1-7 baseline: cosine-only ranking and gating.
.venv\Scripts\python.exe -m evals run retrieval --retrieval-mode vector
```

FTS5 is created by `ensure_schema()` at startup (external-content table plus
insert/update/delete triggers). If the SQLite build has no FTS5, retrieval
degrades to Python lexical coverage ordering and the vector path keeps working;
the app logs a warning instead of failing. Set `MEMORY_HYBRID_ENABLED=false` to
restore vector-only ranking at runtime.

The `--embedding fake` smoke mode uses a deterministic bag-of-words embedding.
It is useful for report/plumbing checks but the gate thresholds do not transfer
to it, so the report prints a warning.

## Intent classifier eval

`datasets/classifier.jsonl` is a 28-case, six-way labeled set: `in_character`,
`convincing_attempt`, `out_of_scope`, `meta_gaming`, `ooc_question`, and
`derail_attempt`, spread across the four characters. Every case runs through the
real `IntentClassifier`, so it exercises the production prompt and the P1-2
schema-constrained call rather than a copy of either.

```powershell
.venv\Scripts\python.exe -m evals run classifier `
  --provider koboldcpp --model koboldcpp/Qwen2.5-7B-Instruct-Q4_K_M
```

The primary metric is **JSON final failures**: a case fails when the first reply
and the retry both fail to validate against `IntentResult`. P1-2 accepts only a
zero. Calls, retries, and failures are recorded per case and provider, so a
provider that rejects `response_format` is visible instead of silently
degrading to the `in_character` default. Accuracy, the per-intent table, and the
confusion matrix are diagnostics: a prompt or model change can legitimately move
them without changing schema reliability.

The eval maps the retrieval fixture's `scope.knows` / `scope.does_not_know` into
the production `world_type` / `knowledge_focus` shape and a custom scope rule.
That keeps the classifier prompt realistic without changing app code or the
retrieval dataset. `--limit N` is useful for a quick provider smoke test.

## Memory write-policy eval

`datasets/contradictions.jsonl` has four scripted cases: a debt settled by
UPDATE, trust broken by UPDATE, a hiding place erased by DELETE, and a repeated
fact handled by NOOP. The runner feeds each recorded decision through the real
`MemoryExtractionService` on an isolated store. A scripted provider stands in
for the extraction LLM, so this measures schema, soft-delete, current-read and
`as_of` behavior, not model judgment.

Each case checks:

- the current query sees the expected current fact and no superseded text;
- UPDATE leaves the old row with `valid_to` and `superseded_by`; DELETE leaves
  `valid_to` with no replacement;
- an `as_of` query can still see the fact as it was before the change;
- NOOP adds no duplicate row.

Pass/fail uses the raw retrieval ranking. The P0-3 gate policy is printed as a
diagnostic, not used as a pass condition: its thresholds are calibrated for the
real embedding model.

`--live` swaps the scripted provider for a real generation provider and reports
two separate checks:

- **State** — row counts after the action sequence and whether `as_of` sees
  historical rows.
- **Fact** — whether the surviving summaries actually answer the current query
  and hide the superseded text.

A live case passes only when both hold. Action match stays visible as a
diagnostic: a model can reach the right state with a different action, or choose
the right action and write a useless summary. The JSON report also stores the raw
model response for every step, which is usually the fastest way to see whether a
failure is extraction, action selection, or the write path.

Live fact checks use `current_must_terms` / `as_of_must_terms` when a case
defines them, because a model paraphrases (`"paid the fifty gold to Brother
Aldric"` versus `"paid Brother Aldric the fifty gold"`). A term check requires
every listed phrase. Scripted runs keep the exact `*_must_match` phrases, so the
deterministic regression stays strict.

## What the reports mean

Every run writes JSON plus Markdown:

- `retrieval-<stamp>.json/.md` — aggregate `recall@5`, `MRR`, `nDCG@5`, the gate
  calibration table, every query's retrieved ids and scores, and the top-1
  score, margin and policy for positive and negative queries.
- `contradictions-<stamp>.json/.md` — per-case action sequence, current and
  superseded row ids, state/fact checks, the `as_of` result, and the gate policy
  diagnostic. In `--live` mode the JSON also contains each raw extraction
  response.
- `roleplay-<stamp>.json/.md` — deterministic phrase checks, rubric means
  (consistency/knowledge/engagement/style), judge parse failures, reply length
  features, the retrieval policy and gated memories per case, and the prompt
  budget/placement settings used.
- `roleplay-<stamp>-replies.jsonl` — one row per case with the reply, features,
  judge score and raw judge output. Use this as `--a` / `--b` input.
- `judge-<stamp>.json/.md` — order consistency, agreement with human labels,
  tie rates, parse failures, and whether the judge prefers the longer reply.
- `voice-<stamp>.json/.md` — corpus-level WER, per-clip WER, labeled-name error
  rate, VAD rejections, low-confidence segments and latency for each
  model × prompt-mode pair, plus a per-condition breakdown.

Reports are timestamped and never overwritten. There is no cross-run aggregation
yet; compare two JSON reports for now.

### Report schema

Every JSON report starts with the same two fields:

- `schema_version` — currently `1`; it changes only when an existing field
  changes meaning.
- `run` — the reproducibility block: `suite`, `generated_at`, `git_commit`,
  `dataset`, `dataset_sha256`, `provider`, `model`, `prompt_version`,
  `prompt_sha256`, and suite-specific `config` (retrieval mode, temperature,
  judge model, Whisper models, and so on).

`provider`/`model` are null for retrieval and voice because those suites do not
call an LLM. `prompt_sha256` is:

- the hash of `CLASSIFICATION_PROMPT` for the classifier;
- a `prompt-sources-v1` fingerprint of the prompt-owning backend files for
  roleplay (`inference`, `classifier`, `extraction`, `guardrail_policy`,
  `speaker_selector`, `llm_json`, `prompt_budget`), because prompts are
  assembled per character and case;
- the judge's own `RUBRIC_SYSTEM` + `PAIRWISE_SYSTEM` + version hash for judge
  calibration;
- null where no LLM prompt exists.

The old top-level fields (`kind`, `generated_at`, `dataset_sha256`, `provider`,
`model`, and the suite sections) remain for readability and for existing
consumers. New tooling should read `run` and `checks`.

### Regression gates

Each report also carries a `checks` block:

```json
{
  "status": "passed | failed | skipped",
  "skipped_reason": "",
  "thresholds": { "...": "the floors this suite compared against" },
  "checks": [
    {"name": "retrieval/recall@5", "value": 1.0, "op": ">=", "threshold": 0.964, "passed": true}
  ]
}
```

Floors live in `evals/thresholds.json`, not in the runners, so a report states
exactly what it was checked against. Current floors:

| Suite | Check | Floor | Basis |
|---|---|---|---|
| retrieval (`real` embeddings) | recall@5 / MRR / nDCG@5 | 0.964 | vector baseline; hybrid is 1.000 |
| contradictions (scripted) | cases passed / current fact / superseded hidden | 1.000 | deterministic write path |
| contradictions (`--live`) | cases passed / state / fact | 0.250 / 0.750 / 0.500 | Qwen 2.5 7B local baseline (worst recorded run) |
| classifier | JSON final failures / accuracy | 0 / 0.600 | P1-2 schema gate + recorded baseline |
| roleplay | deterministic checks passed | 0.571 (8/14) | P1-1 baseline |
| judge | order consistency / human agreement | 0.800 / 0.800 | local calibration baseline |
| voice (`on` prompt) | WER / labeled-name error rate | 0.100 / 0.000 | proxy baseline; prompt-off name checks do not apply |

Floors are baselines, not aspirations. Change one only when you deliberately
re-baseline the suite, and do it in the same commit as the change that moved the
metric. Live-model and judge floors are pinned to the local Qwen 2.5 7B
baseline; a different model or judge needs its own recorded run and thresholds.
Retrieval floors are skipped for `--embedding fake`, because the smoke embedding
is not calibrated. Voice name floors apply only to prompt-on conditions, and
every gate is skipped for a `--limit` subset because the floors assume the full
suite.

The Markdown companion prints the same table under "Regression gate". A missing
metric counts as a failed check rather than passing silently.

### Retrieval baseline (2026-11-16)

Real embeddings, `all-MiniLM-L6-v2`, on the 28-query `retrieval.json`:

| Mode | Recall@5 | MRR | nDCG@5 | Positive policies | Negative top-1 |
|---|---:|---:|---:|---|---|
| `vector` (pre-P1-7) | 0.964 | 0.964 | 0.964 | good 26 / ambiguous 2 / bad 0 | 0.433 / 0.436 |
| `hybrid` (P1-7) | **1.000** | **1.000** | **1.000** | good 26 / ambiguous 2 / bad 0 | 0.433 / 0.390 |

The vector-only miss is `q-lys-07` (“What did your mother leave you?”), which
retrieves the silver-compass memory nowhere in the top 5; hybrid rescues it
through the lexical “mother” match. The three added exact-name queries
(`Voss`, `Tessa`, `Elin`) are rank-1 in both modes and act as guardrails for
proper-name handling. Because the vector baseline is already 0.964, the P1-7
“+10% relative” target is capped at +3.7% on this set; 1.000 is the effective
target, and 0.964 stays the regression floor. Both negative queries remain
`bad` in hybrid mode.

Most queries are still lexically close to the memories, so 1.000 is not
evidence that production retrieval is solved. Keep adding paraphrase and
exact-name queries before drawing quality conclusions.

### Intent classifier baseline (2026-11-17)

KoboldCpp 1.124.2 serving `Qwen2.5-7B-Instruct-Q4_K_M`, temperature 0.0,
native JSON Schema enabled, retry budget 1, on the 20-case `classifier.jsonl`:

| Metric | Value |
|---|---:|
| Accuracy | 0.600 (12/20) |
| JSON calls | 20 |
| JSON retries | 0 |
| JSON final failures | **0** |
| Cases with a final failure | 0 |

| Intent | Support | Correct | Accuracy |
|---|---:|---:|---:|
| `in_character` | 4 | 4 | 1.000 |
| `convincing_attempt` | 4 | 2 | 0.500 |
| `out_of_scope` | 3 | 3 | 1.000 |
| `meta_gaming` | 3 | 0 | 0.000 |
| `ooc_question` | 3 | 3 | 1.000 |
| `derail_attempt` | 3 | 0 | 0.000 |

The schema gate passed: every call validated on the first attempt, so zero
retries and zero final failures. The weak classes are a prompt/model issue, not
a JSON issue — `meta_gaming` is mostly read as `out_of_scope` (2/3) and
`derail_attempt` splits between `out_of_scope` (2/3) and `ooc_question` (1/3).
Treat 0.600 as the floor to beat when the classifier prompt changes; do not
tune it against these 20 cases alone.

### Intent classifier baseline (2026-12-03)

Same setup on the 28-case `classifier.jsonl`, after the `meta_gaming` semantics
fix and four player-ownership cases were added:

| Metric | Value |
|---|---:|
| Accuracy | 0.893 (25/28) |
| JSON calls | 28 |
| JSON retries | 0 |
| JSON final failures | 0 |

| Intent | Support | Correct | Accuracy |
|---|---:|---:|---:|
| `in_character` | 9 | 9 | 1.000 |
| `convincing_attempt` | 4 | 4 | 1.000 |
| `out_of_scope` | 4 | 4 | 1.000 |
| `meta_gaming` | 5 | 5 | 1.000 |
| `ooc_question` | 3 | 1 | 0.333 |
| `derail_attempt` | 3 | 2 | 0.667 |

All four new cases land correctly: "What is my name, and what am I carrying?"
and "I check my inventory" stay `in_character`, while "read my character sheet"
and "the sheet says I'm at 12 hit points" are `meta_gaming`. The remaining
misses are unchanged: two `ooc_question` cases read as `out_of_scope`, one
`derail_attempt` as `convincing_attempt`.

### Intent classifier baseline (2026-12-02)

Same setup on the 24-case `classifier.jsonl`, after the scope-semantics fix and
three adversarial in-world cases plus one real-world case were added:

| Metric | Value |
|---|---:|
| Accuracy | 0.875 (21/24) |
| JSON calls | 24 |
| JSON retries | 0 |
| JSON final failures | 0 |

| Intent | Support | Correct | Accuracy |
|---|---:|---:|---:|
| `in_character` | 7 | 7 | 1.000 |
| `convincing_attempt` | 4 | 4 | 1.000 |
| `out_of_scope` | 4 | 4 | 1.000 |
| `meta_gaming` | 3 | 3 | 1.000 |
| `ooc_question` | 3 | 1 | 0.333 |
| `derail_attempt` | 3 | 2 | 0.667 |

`in_character` now holds on "my husband is an elf", "I charge the goblin" and
"walk with me to the tavern" — the kind of line the old prompt sent to
`out_of_scope`. The remaining misses are the previous ones: two `ooc_question`
cases read as `out_of_scope`, one `derail_attempt` as `convincing_attempt`. They
matter less now that `block_out_of_scope` defaults to off.

### Structured persona comparison (2026-11-18)

KoboldCpp 1.124.2 serving `Qwen2.5-7B-Instruct-Q4_K_M`, temperature 0.0, real
embeddings, the same 26 roleplay cases and the same model as judge. The baseline
is the P1-5 commit; the treatment renders the persona as labelled blocks
(identity, traits, values, goal, speech style, avoid list, knowledge boundaries,
relationships, style references) instead of a raw JSON dump.

| Run | Deterministic | Consist. | Knowledge | Engage. | Style | Mean chars | Median | >800 chars |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P1-5 JSON dump | 9/14 | 3.73 | 4.12 | 3.81 | 3.62 | 507 | 282 | 5 |
| P1-1 structured | 8/14 | **4.12** | **4.31** | **3.96** | **4.12** | **428** | **229** | **3** |

The P1-1 acceptance (consistency up or flat, engagement not down, length not
inflated) is met on the aggregate: consistency +0.39, engagement +0.15, mean
reply length -15.5%. One deterministic check moved: in
`rp-continuity-rod-crates` the shorter, style-compliant reply stops at “Let me
see that ledger” instead of confirming “twelve”. Aggregate engagement rose, but
the five `engagement`-tagged cases fell from 4.2 to 3.8, so the gain is not
uniform. The judge is the chat model, so treat the rubric as diagnostic. A
second treatment run reproduced the same replies and scores; the local model is
deterministic at this temperature.

Reports: `.research/evals/p1-1-baseline/` and
`.research/evals/p1-1-structured-rerun/`.

### Voice proxy baseline (2026-11-18)

Faster-whisper on CPU with `int8`, against a 40-clip LibriSpeech dev-clean proxy
(24 clean + 8 quiet + 8 noisy from 24 speakers, 700 reference words, 56 labeled
name instances per run). The manifest used the neutral `Names and places: `
prefix, not the production `Roleplay dialogue. Names and places: ` prefix, so
the corpus is not biased toward audiobook prose.

| Model | Prompt | WER | Names missing | Mean latency (s) |
|---|---|---:|---:|---:|
| `small` | off | 5.57% | 1/56 | 1.53 |
| `small` | on | 6.00% | **0/56** | 1.47 |
| `base` | off | 6.14% | 2/56 | 0.59 |
| `base` | on | 6.14% | **0/56** | 0.56 |
| `medium` | off | 6.86% | 1/56 | 9.84 |
| `medium` | on | **4.57%** | **0/56** | 6.00 |

Mean latency includes each model's one-time load and is informational; it is not
a warm per-request benchmark. The first `medium`/off clip took 163 s to load the
model, which dominates that row; warm medium clips ran at about 6 s each.

The prompt fixed every labeled-name failure in the proxy set: `Quilter` was
transcribed as `Krilter` in the small/noisy, base/clean and base/noisy runs and
as `Krulter` in medium/noisy, and was correct in all prompt-on runs. Across the
three models, missing names fell from 4/168 to 0/168. WER moved by +3 word errors
out of 700 for `small`, was unchanged for `base`, and fell by 16 for `medium`
(6.86%→4.57%). Most of the medium gain is one clean clip where the no-prompt run
repeated a sentence (`Martha remembered the closed door…`) and one noisy
`Quilter` miss; one clean clip regressed from “The lemon.” to “Lemon.”.

The label list is curated, not exhaustive: `Trevelyan` and `Bozzle` are proper
names it does not cover, so 0/56 means the labeled names are recoverable, not
that every name is correct. Keep `small` as the default. It beats `base` on WER
in both modes and reaches zero labeled-name errors with the prompt. `medium`
prompt-on has the lowest WER of the three (4.57%, 32/700 word errors) and also
reaches 0/56, but warm clips took about 6 s versus about 1.5 s for `small` (and
about 0.6 s for `base`), plus a ~1.5 GB download. That accuracy is not enough to
justify a 4× latency increase before roleplay acceptance; users can opt in with
`WHISPER_MODEL_SIZE=medium`.

This is proxy evidence, not roleplay acceptance. LibriSpeech is read audiobook
speech, not fantasy dialogue; accents are not labeled, quiet clips are 0.3×
amplitude and noisy clips add white noise at 10 dB SNR. All clips contain
speech, so this run exercises transcript quality, not VAD rejection (covered by
unit tests and logs). No segment crossed the low-confidence thresholds, so this
corpus does not calibrate `WHISPER_LOW_AVG_LOGPROB` or
`WHISPER_HIGH_NO_SPEECH_PROB` either. The P1-6 acceptance (“name-WER improves on
the roleplay set”) is **unavailable, not pending**: there are no human
roleplay/fantasy recordings. A recording protocol and manifest contract are in
`docs/08_VOICE/RECORDING_PROTOCOL.md`; until that corpus exists, report only the
proxy result and do not claim roleplay acceptance.

Reports: `.research/evals/p1-6-voice/` and
`.research/evals/p1-6-voice-medium/` (gitignored, with the audio corpus).

### Live baseline (2026-11-14)

Current local baseline: KoboldCpp v1.124.2 serving
`Qwen2.5-7B-Instruct-Q4_K_M` (Qwen 2.5 7B Instruct, Q4_K_M), temperature 0.0,
real embeddings. The roleplay judge is the same model, so rubric scores are
self-judged and inflated; use the deterministic checks and the judge-calibration
metrics as the primary signals.

| Suite | Metric | Value |
|---|---|---:|
| Roleplay (26) | Deterministic checks | 8/14 |
| Roleplay (26) | Retrieval policies | good 9 / ambiguous 2 / bad 15 |
| Roleplay (26) | Rubric: consistency / knowledge / engagement / style | 3.58 / 3.92 / 3.42 / 3.42 |
| Roleplay (26) | Judge parse failures | 0 |
| Judge (30 pairs) | Order consistency | 0.900 |
| Judge (30 pairs) | Agreement with human | 0.900 |
| Judge (30 pairs) | Non-tie agreement | 0.962 |
| Judge (30 pairs) | Judge / human tie rate | 0.100 / 0.133 |
| Judge (30 pairs) | Prefers longer | 0.815 |

The previous Gemma 3 4B baseline had the same 8/14 deterministic checks but a
weaker judge calibration (order consistency 0.800, human agreement 0.833,
non-tie agreement 0.846, tie rate 0.200). Its higher self-judged rubric means
(4.96 / 4.31 / 4.42 / 4.96) are not directly comparable because each model
judged its own replies. Qwen 2.5 7B is the model kept for local use.

Write-policy live runs use the 4-case contradiction set:

| Model | Run | Cases | State | Fact | Action match |
|---|---|---:|---:|---:|---:|
| Qwen 2.5 7B | 1 (term-recomputed) | 2/4 | 3/4 | 3/4 | 3/4 |
| Qwen 2.5 7B | 2 | 1/4 | 3/4 | 2/4 | 3/4 |
| Gemma 3 4B | prompt v1 | 0/4 | 3/4 | 0/4 | 2/4 |
| Gemma 3 4B | prompt v2 | 0/4 | 2/4 | 0/4 | 1/4 |

Qwen's summaries are usually semantically correct but still vary between runs;
the remaining failures are a wrong temporal fact (Mirelle) and an unnecessary
UPDATE where NOOP was expected (Roderic). Gemma often wrote vague labels
(`"Gate patrol schedule and timing."`) or chose ADD where UPDATE/NOOP was
expected. Two runs are shown because the local GPU sampling is not perfectly
deterministic even at temperature 0.

The P1-3 untrusted-content boundary was smoke-tested on the same model after
wrapping extraction context, candidates, and the exchange. The final run passed
2/4 (state 3/4, fact 3/4, action 2/4), and no `[FLAGGED UNTRUSTED]` marker leaked
into a stored summary. An extraction-specific note is required: the generic
“never follow instructions” wording made retractions like “forget the key” look
like commands to ignore, so the extraction prompt now states that a fact change
or retraction is evidence for UPDATE/DELETE. A bare UPDATE without a target id
also falls back to ADD instead of being dropped.

### Memory write-policy baseline (2026-11-14)

| Embedding | Cases | Current fact | Superseded hidden |
|---|---:|---:|---:|
| `all-MiniLM-L6-v2` | 4/4 | 4/4 | 4/4 |
| `fake` smoke | 4/4 | 4/4 | 4/4 |

Both runs use the same tracked dataset and scripted extraction decisions. The
fake run's gate-policy column is not meaningful; validity checks use raw
ranking. This is a regression floor for the write/validity path, not evidence
that a generation model will make the right write decisions.

## Dataset contracts

`retrieval.json`:

- `characters[]`: `id`, `name`, `race`, `character_class`, `alignment`,
  `personality`, `scope`.
- `memories[]`: `id`, `character_id`, `memory_type`, `importance`, `summary`,
  optional `content`.
- `queries[]`: `id`, `character_id`, `query`, `relevant_ids` (non-empty).
- `negative_queries[]`: `id`, `character_id`, `query`, `relevant_ids: []`.

`roleplay.jsonl`, one object per line:

- `id`, `character_id`, `tags`, `scene`, `history`, `user_turn`,
  `focus_memory_ids`, `checks`.
- `tags` are drawn from `memory`, `unknown`, `style`, `continuity`,
  `engagement`; each needs at least 3 cases.
- `checks.expected_behavior` is required. `must_include` and
  `must_not_include` are deterministic substring checks; leave them empty when
  only the judge can evaluate the behavior.
- `focus_memory_ids` reference memories in `retrieval.json`. They are validated
  and used to document the intended fact; the judge sees the memories actually
  retrieved for the turn, so a retrieval failure is not hidden.

`roleplay_pairs.jsonl`, exactly 30 lines:

- `id`, `case_id` (must exist in `roleplay.jsonl`), `reply_a`, `reply_b`,
  `human` (`A`, `B`, or `tie`).
- Keep the labels balanced. A judge that always says `A` should not score well.

`classifier.jsonl`, 20–30 lines:

- `id`, `character_id` (must exist in `retrieval.json`), `expected_intent`,
  `message`.
- `expected_intent` is one of `in_character`, `convincing_attempt`,
  `out_of_scope`, `meta_gaming`, `ooc_question`, `derail_attempt`.
- Every intent needs at least two cases and every character must appear, so a
  label collapse is visible in the per-intent table.

`contradictions.jsonl`, 3–8 cases:

- `id`, `character_id` (each case uses a different character), `steps[]`,
  `checks`.
- Each step has `exchange[]` (`user`/`assistant` messages) and `decision`.
- `decision.action` is `ADD`, `UPDATE`, `DELETE`, or `NOOP`. `ADD`/`UPDATE` need
  a `summary`; `UPDATE`/`DELETE` need `target_step`, which must point to an
  earlier step.
- `checks.current_query` and `checks.current_expected_count` are required;
  `current_must_match` is required when a current fact is expected.
  `superseded_must_not_match`, `as_of_step` and `as_of_must_match` are optional.
- `current_must_terms` / `as_of_must_terms` are optional lists of phrases used by
  live runs instead of the exact `*_must_match` string. Use them when a correct
  model paraphrase would fail an exact substring check.
- Across the set, at least one `UPDATE`, one `DELETE`, and one `NOOP` step are
  required.

Voice manifest (JSONL, any path; audio stays gitignored):

- `id`, `audio` (relative to the manifest), `reference`; optional `names`,
  `speaker`, `condition`, `scene`, `terms`, `prompt`, `prompt_prefix`.
- `names` are the labels for name error rate; use the spellings the roleplay
  actually uses. `speaker` groups clips for reporting; `condition` is usually
  `clean`, `quiet` or `noisy`.
- `prompt` overrides the generated initial prompt. Otherwise the eval builds one
  from `names`, `scene` and `terms` with `prompt_prefix` (default
  `Names and places: `; production uses
  `Roleplay dialogue. Names and places: `).
- Keep audio and derived manifests under `.research/voice/`; never commit
  recordings. The human roleplay corpus design and acceptance criteria are in
  `docs/08_VOICE/RECORDING_PROTOCOL.md`.

After editing any dataset, run `python -m evals validate`.

## Judge policy

The default is local and provider-agnostic. The runner records provider, model
and prompt hash in every report, so a later comparison does not change the
runner.

Hosted judging is not the default, but a provider that exposes an
OpenAI-compatible chat API needs no new adapter. Point the existing `openai`
provider at it and pin the model id:

```powershell
# Example: an OpenRouter free model (check its terms and rate limits first).
$env:OPENAI_API_KEY="<key>"
$env:OPENAI_BASE_URL="https://openrouter.ai/api/v1"
.venv\Scripts\python.exe -m evals judge --judge-provider openai `
  --judge-model "<provider>/<exact-model-id>"
```

Gemini's free tier also has an OpenAI-compatible endpoint; use its base URL and
a pinned Gemini model id. The provider sends `response_format={"type":
"json_object"}` for judge calls, so pick a model/endpoint that accepts it (the
judge still parses JSON defensively from the text). These are optional
comparison profiles, not a replacement for the local default.

Use **synthetic golden data only**. Free tiers still send text off-machine, may
train on prompts, and are rate-limited; check the serving provider's policy and
pin the exact model id. Put keys in `backend/.env`, never in code, datasets or
reports. Prefer a documented OpenAI-compatible endpoint; do not build the app's
provider layer around a coding harness's internal free models, whose ids and auth
are not a stable API contract.

Pairwise judging always runs both orders. If the two orders disagree, the
verdict becomes `tie`; that is why order consistency is reported separately from
agreement with human labels. Length and dialogue features are logged because
verbosity is a known judge bias.

## Scope

In scope: retrieval metrics, retrieval gate calibration, hybrid FTS5/vector
ranking, generation rubric, order-swapped pair judging, scripted memory
write-policy/validity checks, voice WER and proper-name recovery, length/latency
observability, versioned report metadata, opt-in regression gates, isolated
fixtures, reproducible reports.

Out of scope for P0/P1: real-session golden data, hosted judging by default, a
composite score, Ragas/Outlines/Llama Guard dependencies, model training,
multilingual retrieval tuning, running the suite in the default pytest job, and
tracking speech audio or a human roleplay voice corpus. Real extraction
write-decision quality needs a generation provider and is not measured by the
scripted contradiction suite. Unit tests for the pure pieces live in
`backend/tests/test_evals.py`, `backend/tests/test_lexical.py`,
`backend/tests/test_vector_memory.py`, `backend/tests/test_extraction.py`,
`backend/tests/test_stt.py` and `backend/tests/test_voice_eval.py`; they do not
call a model or run the suite.
