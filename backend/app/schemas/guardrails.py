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

# Defaults keep the four actionable intents in the policy so they are still
# classified and logged, but both hard walls are off: a wrong scope or
# meta-gaming call used to replace a reply with a canned line and silently cut
# the scene, while disagreement, refusal and questions about the player's own
# belongings are ordinary roleplay. Sensitive-data scanning stays on in both
# directions.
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
    # Off by default: `out_of_scope` is still classified and logged, but the
    # character answers instead of being replaced by a canned deflection. Turn
    # it on per character when you want hard scope walls.
    block_out_of_scope: bool = False
    # Off by default for the same reason as `block_out_of_scope`: the
    # classifier still labels and logs the turn, but the character answers.
    # Turn it on per character when you want table mechanics kept out.
    block_meta_gaming: bool = False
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
