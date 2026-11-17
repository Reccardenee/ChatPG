from typing import Literal

from pydantic import BaseModel, Field, field_validator

# Input policy categories. The first four are the intents `_begin_turn` can
# block; `pii` and `secret` are handled by the deterministic scanner in
# `app/services/guardrail_policy.py`. Prompt-injection handling stays in the
# P1-3 untrusted-content boundary, which flags content instead of blocking it.
InputCategory = Literal[
    "out_of_scope",
    "meta_gaming",
    "ooc_question",
    "derail_attempt",
    "pii",
    "secret",
]

# Output policy categories. `ooc` covers the existing character-integrity
# validator. The remaining labels are a shared taxonomy for future moderation;
# only `private_data`, `pii` and `secret` have deterministic checks here.
OutputCategory = Literal[
    "ooc",
    "private_data",
    "hate",
    "self_harm",
    "sexual_minors",
    "pii",
    "secret",
]
# A validator result may also carry "none" when it found no category.
ValidationCategory = Literal[
    "none",
    "ooc",
    "private_data",
    "hate",
    "self_harm",
    "sexual_minors",
    "pii",
    "secret",
]

OUTPUT_CATEGORIES = (
    "ooc",
    "private_data",
    "hate",
    "self_harm",
    "sexual_minors",
    "pii",
    "secret",
)

# Defaults preserve the pre-P1-4 blocking behavior: the four actionable
# intents are on, and sensitive-data scanning is on for both directions.
# The broader moderation labels stay available but are not acted on until a
# roleplay-aware classifier is measured (an explicit P2 item).
DEFAULT_INPUT_CATEGORIES = (
    "out_of_scope",
    "meta_gaming",
    "ooc_question",
    "derail_attempt",
    "pii",
    "secret",
)
DEFAULT_OUTPUT_CATEGORIES = ("ooc", "private_data", "pii", "secret")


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
    # Block the reply when the response validator is unavailable or cannot
    # return valid JSON. Strictness 5 still implies fail-closed.
    fail_closed: bool = False
    # Shared input/output policy. An intent or validator category only acts
    # when it is listed here; the older per-intent booleans still apply too.
    input_categories: list[InputCategory] = list(DEFAULT_INPUT_CATEGORIES)
    output_categories: list[OutputCategory] = list(DEFAULT_OUTPUT_CATEGORIES)
    # Deterministic sensitive-data scan: redact in place, or block the turn.
    # The scan runs on outbound prompts and replies even when `enabled` is
    # false, because a provider leak is data hygiene rather than roleplay
    # moderation.
    pii_action: Literal["redact", "block"] = "redact"
    # Extra regular expressions treated as secrets. Invalid patterns are
    # logged and skipped at scan time instead of invalidating the character.
    custom_patterns: list[str] = []
    # Allow DM slash-commands (/act, /say, /inject, ...) for this character.
    dm_override: bool = True
    log_violations: bool = True
    custom_scope_rules: list[str] = []

    @field_validator("input_categories", "output_categories")
    @classmethod
    def _dedupe_categories(cls, value):
        return list(dict.fromkeys(value))


DEFAULT_GUARDRAILS = GuardrailsConfig()
