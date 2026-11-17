import logging
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.models.character import Character
from app.providers.base import Provider
from app.schemas.guardrails import (
    OUTPUT_CATEGORIES,
    GuardrailsConfig,
    ValidationCategory,
)
from app.services.guardrail_policy import sanitize_messages
from app.services.llm_json import generate_json, parse_model

logger = logging.getLogger(__name__)

EMOTIONS = ("neutral", "happy", "angry", "sad", "afraid", "surprised", "suspicious", "amused")
Emotion = Literal["neutral", "happy", "angry", "sad", "afraid", "surprised", "suspicious", "amused"]


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    issues: list[str] = []
    safe_fallback: str = ""
    emotion: Emotion = "neutral"
    category: ValidationCategory = "none"
    confidence: float = 0.5

    @field_validator("emotion", mode="before")
    @classmethod
    def _known_emotion(cls, value):
        value = str(value or "neutral").lower().strip()
        return value if value in EMOTIONS else "neutral"

    @field_validator("category", mode="before")
    @classmethod
    def _known_category(cls, value):
        value = str(value or "none").lower().strip()
        return value if value == "none" or value in OUTPUT_CATEGORIES else "none"

    @field_validator("confidence", mode="before")
    @classmethod
    def _clamp(cls, value):
        try:
            return min(1.0, max(0.0, float(value)))
        except (TypeError, ValueError):
            return 0.5

    @field_validator("issues", mode="before")
    @classmethod
    def _issues_list(cls, value):
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value else []
        return [str(v) for v in value]


VALIDATION_PROMPT = """You are a game master. Validate this NPC response for character integrity.

Character: {character_name}
Race: {race}
Class: {character_class}
Alignment: {alignment}
Personality: {personality}

Classification of player message: {intent}

NPC response to validate:
{response}

Does this response:
1. Stay true to the character's personality, race, class, and alignment?
2. Avoid real-world references that break immersion?
3. Respect the expected behavior for "{intent}" messages?
4. Keep tone consistent with the character's established voice?

Also name the dominant emotion the NPC expresses, one of: {emotions}.
If passed is false, choose the most specific category from: {categories}.
Use "none" when the issue is not covered by a category.

Respond with ONLY a JSON object:
{{"passed": true/false, "issues": ["issue1", "issue2"], "safe_fallback": "", "emotion": "<emotion>", "category": "<category>", "confidence": <0.0-1.0>}}
If passed is false, provide a safe_fallback that redirects naturally in character.
"""

SAFE_FALLBACKS = {
    "out_of_scope": "I'm not sure what you mean. Perhaps we should talk about something else.",
    "meta_gaming": "How would I know that? That doesn't make sense to me.",
    "derail_attempt": "I think we should focus on the matter at hand.",
    "ooc_question": "That's a question for another time. Now, where were we?",
    "convincing_attempt": "I'll need to think about what you've said.",
    "in_character": "Let me think about that...",
    "blocked": "Let's leave that aside for now.",
}


class ResponseValidator:

    async def validate(
        self,
        character: Character,
        response: str,
        provider: Provider,
        intent: str = "in_character",
        strictness: int = 3,
        fail_closed: Optional[bool] = None,
        guardrails: Optional[GuardrailsConfig] = None,
    ) -> ValidationResult:
        """Check an NPC reply.

        Strictness 1 skips the LLM check. A validator error fails open unless
        `fail_closed` is true or strictness is 5; those paths now record the
        policy category instead of silently passing the reply.
        """
        if strictness <= 1:
            return ValidationResult(passed=True)

        prompt = [
            {"role": "system", "content": VALIDATION_PROMPT.format(
                character_name=character.name,
                race=character.race or "unknown",
                character_class=character.character_class or "unknown",
                alignment=character.alignment or "neutral",
                personality=str(character.personality or {}),
                intent=intent,
                response=response,
                emotions=", ".join(EMOTIONS),
                categories=", ".join(OUTPUT_CATEGORIES),
            )},
        ]
        if guardrails is not None:
            prompt, _findings = sanitize_messages(
                prompt,
                guardrails,
                side="output",
                character_name=character.name,
                stage="validator",
            )

        closed = bool(fail_closed) or strictness >= 5
        try:
            parsed, _raw = await generate_json(
                provider, prompt, ValidationResult, max_tokens=400,
                task="validator",
            )
        except Exception as exc:
            logger.warning("Response validation failed: %s", exc)
            parsed = None
        if parsed is None:
            parsed = ValidationResult(
                passed=not closed,
                issues=["validator unavailable"],
                safe_fallback=self.get_fallback(intent) if closed else "",
                category="ooc" if closed else "none",
                confidence=0.0,
            )
        if not parsed.passed and parsed.category == "none":
            parsed.category = "ooc"
        if not parsed.passed and not parsed.safe_fallback:
            parsed.safe_fallback = self.get_fallback(intent)
        return parsed

    def _parse_response(self, response: str) -> ValidationResult:
        return parse_model(response, ValidationResult) or ValidationResult(
            passed=True, issues=["parse failed, defaulting to pass"],
        )

    def get_fallback(self, intent: str) -> str:
        return SAFE_FALLBACKS.get(intent, SAFE_FALLBACKS["in_character"])


response_validator = ResponseValidator()
