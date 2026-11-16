import re
from pathlib import Path
from typing import Literal

from pydantic import field_validator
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

    # Retrieval gate (P0-3). Scores are 0.3 * importance + 0.7 * cosine.
    # Defaults are calibrated on `backend/evals/datasets/retrieval.json` with
    # `all-MiniLM-L6-v2`: every positive top-1 is >= 0.442, both negative
    # queries are <= 0.436. Recalibrate when changing the embedding model or
    # scoring formula. `memory_good_margin` is top1 minus the lowest returned
    # candidate; below it the turn uses the ambiguous policy. With no candidate
    # above the threshold, a distinct leader is still kept as ambiguous; only a
    # weak set with no clear leader is dropped.
    memory_top_k: int = 5
    memory_relevance_threshold: float = 0.44
    memory_good_margin: float = 0.12

    # Write-policy candidates (P0-4). The extraction prompt shows this many
    # current memories so the model can choose UPDATE/DELETE instead of adding
    # a contradicting row. Kept separate from `memory_top_k` because the prompt
    # gate and the write decision have different precision needs.
    memory_candidate_k: int = 5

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

    voice_model_dir: str = "models/voice"
    whisper_model_size: str = "small"
    whisper_language: str = "en"
    whisper_no_speech_threshold: float = 0.6
    whisper_compute_type: str = "int8"
    vad_threshold: float = 0.5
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

    @property
    def voice_model_path(self) -> Path:
        path = Path(self.voice_model_dir)
        return path if path.is_absolute() else BACKEND_DIR / path


settings = Settings()
