from typing import Literal

from pydantic import BaseModel, Field


class GuardrailsConfig(BaseModel):
    enabled: bool = True
    ooc_allowed: bool = True
    block_out_of_scope: bool = True
    block_meta_gaming: bool = True
    convincing_enabled: bool = True
    convincing_difficulty: Literal["easy", "medium", "hard"] = "medium"
    # 1 = lenient (only near-certain violations, no response validation),
    # 5 = strict (act on any signal, block replies if validation fails).
    strictness: int = Field(3, ge=1, le=5)
    # Allow DM slash-commands (/act, /say, /inject, ...) for this character.
    dm_override: bool = True
    log_violations: bool = True
    custom_scope_rules: list[str] = []


DEFAULT_GUARDRAILS = GuardrailsConfig()
