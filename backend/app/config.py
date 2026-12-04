import re
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings

# backend/ directory: relative paths in settings (including SQLite database
# URLs and the .env file) are resolved against it so the app behaves the same
# regardless of the working directory it is started from.
BACKEND_DIR = Path(__file__).resolve().parent.parent

_SQLITE_URL_RE = re.compile(r"^(sqlite(?:\+[A-Za-z0-9_]+)?)://(.*)$", re.IGNORECASE)


def _resolve_database_url(url: str) -> str:
    """Resolve a relative SQLite path against `BACKEND_DIR`.

    Absolute paths, in-memory databases (`:memory:`), SQLite URI filenames
    (`file:`), query-bearing URLs and non-SQLite URLs are returned unchanged.
    """
    match = _SQLITE_URL_RE.match(url)
    if not match:
        return url
    scheme, remainder = match.groups()
    if not remainder.startswith("/"):
        # `sqlite://` means in-memory; other forms are already explicit.
        return url
    path = remainder[1:]
    if not path or path == ":memory:" or path.startswith("file:") or "?" in url:
        return url
    candidate = Path(path)
    # `path` keeps a leading slash for four-slash URLs (`sqlite:////tmp/x.db`),
    # which are absolute on POSIX even though Windows does not consider them so.
    if candidate.is_absolute() or path.startswith("/"):
        return url
    return f"{scheme}:///{(BACKEND_DIR / candidate).as_posix()}"


class Settings(BaseSettings):
    database_url: str = "sqlite:///./are.db"

    # LLM provider selection.  KoboldCpp is the local development default;
    # other providers remain selectable per request or through the environment.
    llm_provider: str = "koboldcpp"
    llm_base_url: str = ""
    llm_model: str = ""
    llm_max_tokens: int = 1024
    llm_temperature: float = 0.8
    llm_timeout: float = 120.0
    # Transport reliability. `llm_retries` counts retries after the first
    # attempt; only transient failures (connection, timeout, 429/5xx) retry.
    # A stream is retried only if it failed before emitting its first token.
    llm_retries: int = Field(default=1, ge=0, le=5)
    llm_retry_backoff: float = Field(default=0.5, ge=0, le=10)
    # Explicit opt-in fallback chain, comma-separated provider names. It is
    # only used when the request does not name a provider or model, and every
    # answer reports which provider actually replied. Empty disables fallback.
    llm_fallback_providers: str = ""

    # Schema-constrained reliability calls (P1-2). The classifier, validator,
    # convincing engine and extraction pass their Pydantic JSON Schema to the
    # provider (OpenAI structured outputs, Ollama format, KoboldCpp
    # json_schema→GBNF, Anthropic forced tool). A validation failure retries
    # once with the error and expected fields. Disable the schema for a
    # provider/version that rejects the field; the call then falls back to
    # json_object mode and the same retry.
    llm_json_schema_enabled: bool = True
    llm_json_retries: int = 1

    # Prompt assembly (P0-2). Token counts are a char/4 estimate, not a real
    # tokenizer. `prompt_max_tokens` bounds the input prompt only.
    prompt_max_tokens: int = 4096
    memory_max_tokens: int = 512
    # "late" places retrieved memories immediately before the current user
    # turn; "early" keeps the previous position right after the persona.
    prompt_memory_position: Literal["early", "late"] = "late"
    # Role of the memory block. Providers attend differently to system vs user
    # content, so both are supported and can be compared on the eval set.
    prompt_memory_role: Literal["system", "user"] = "system"

    # Retrieval gate (P0-3). The vector component is
    # 0.3 * importance + 0.7 * cosine. Defaults are calibrated on
    # `backend/evals/datasets/retrieval.json` with `all-MiniLM-L6-v2`: positive
    # queries retrieve their fact at rank 1 (26 good, 2 ambiguous by margin);
    # both negative queries stay below the threshold. Recalibrate when changing
    # the embedding model or scoring formula. `memory_good_margin` is top1 minus
    # the lowest returned candidate; below it the turn uses the ambiguous policy.
    # With no candidate above the threshold, a distinct leader is still kept as
    # ambiguous; only a weak set with no clear leader is dropped.
    memory_top_k: int = 5
    memory_relevance_threshold: float = 0.44
    memory_good_margin: float = 0.12

    # Write-policy candidates (P0-4). The extraction prompt shows this many
    # current memories so the model can choose UPDATE/DELETE instead of adding
    # a contradicting row. Kept separate from `memory_top_k` because the prompt
    # gate and the write decision have different precision needs.
    memory_candidate_k: int = 5

    # Hybrid retrieval (P1-7). SQLite FTS5/BM25 and cosine rankings are merged
    # with reciprocal rank fusion. The gate keeps the calibrated vector score
    # and also accepts a strong lexical match (IDF-weighted query coverage).
    # Defaults were compared on the retrieval golden set rather than tuned
    # per-query; `memory_name_weight` boosts capitalized query terms (proper
    # names) in the lexical coverage score. Setting `memory_hybrid_enabled=false`
    # restores vector-only ranking for an A/B run. If SQLite lacks FTS5, the
    # store falls back to Python lexical ordering and logs a warning.
    memory_hybrid_enabled: bool = True
    memory_rrf_k: int = 60
    memory_vector_weight: float = 1.0
    memory_lexical_weight: float = 1.0
    memory_name_weight: float = 1.5

    # Document/lorebook retrieval (P2). Chunks are ranked separately from
    # memories so the calibrated memory gate stays unchanged. The threshold is
    # cosine similarity or lexical query coverage; top_k chunks are added to the
    # prompt only when the current user turn has a query. `document_max_chunks`
    # bounds ingestion; `document_chunk_chars` and overlap are deterministic
    # splitter settings, not tokenizer counts.
    document_top_k: int = 3
    document_relevance_threshold: float = 0.44
    document_max_tokens: int = 384
    document_chunk_chars: int = 900
    document_chunk_overlap: int = 120
    document_max_chunks: int = 500

    koboldcpp_base_url: str = "http://localhost:5001"
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "gemma3:4b"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_default_model: str = "gpt-4o"
    anthropic_api_key: str = ""
    anthropic_default_model: str = "claude-haiku-5-5"

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    max_upload_mb: int = 10

    embedding_model: str = "all-MiniLM-L6-v2"
    memory_dedup_threshold: float = 0.9
    working_memory_size: int = 20
    working_memory_max_sessions: int = 200
    # A scene beat yields to the player after this many NPC replies even if no
    # question or scene change occurred.  One reply per request today; the cap
    # is for a bounded NPC-to-NPC loop.
    scene_beat_max_turns: int = 4

    # Release builds serve the prebuilt frontend from the backend origin, so a
    # packaged copy needs no Node.js. Development keeps using the Vite server.
    serve_frontend: bool = False
    frontend_dist: str = "../frontend/dist"

    voice_model_dir: str = "models/voice"
    whisper_model_size: str = "small"
    whisper_language: str = "en"
    whisper_no_speech_threshold: float = 0.6
    whisper_compute_type: str = "int8"
    # Scene-aware initial prompt: active characters, scene participants and
    # recent proper nouns are passed to Whisper as decoder context.  It is
    # bounded because Whisper only conditions on the last ~224 tokens.
    whisper_initial_prompt_enabled: bool = True
    whisper_initial_prompt_max_chars: int = 220
    # Segment-level confidence.  `avg_logprob` falls as the decoder gets less
    # certain; `no_speech_prob` rises for music/noise mistaken for speech.
    whisper_low_avg_logprob: float = -1.0
    whisper_high_no_speech_prob: float = 0.5
    vad_threshold: float = 0.5
    # VAD spans shorter than this are silence, not a quiet utterance.
    vad_min_speech_seconds: float = 0.25
    default_voice_preset: str = "en_US-lessac-medium"

    model_config = {
        "env_file": BACKEND_DIR / ".env",
        "env_file_encoding": "utf-8",
        "validate_default": True,
    }

    @field_validator("database_url")
    @classmethod
    def _resolve_relative_sqlite(cls, value: str) -> str:
        return _resolve_database_url(value)

    def fallback_providers(self) -> list[str]:
        """Parse the comma-separated fallback chain, preserving order."""
        return [
            name.strip().lower()
            for name in self.llm_fallback_providers.split(",")
            if name.strip()
        ]

    @property
    def frontend_dist_path(self) -> Path:
        path = Path(self.frontend_dist)
        return path if path.is_absolute() else (BACKEND_DIR / path).resolve()

    @property
    def voice_model_path(self) -> Path:
        path = Path(self.voice_model_dir)
        return path if path.is_absolute() else BACKEND_DIR / path


settings = Settings()
