from typing import Optional
from pydantic import BaseModel


class GuardrailsConfig(BaseModel):
    enabled: bool = True
    ooc_allowed: bool = True
    block_out_of_scope: bool = True
    block_meta_gaming: bool = True
    convincing_enabled: bool = True
    convincing_difficulty: str = "medium"
    strictness: int = 3
    dm_override: bool = True
    log_violations: bool = True
    custom_scope_rules: list[str] = []


DEFAULT_GUARDRAILS = GuardrailsConfig()
