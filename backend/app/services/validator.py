import logging
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.models.character import Character
from app.providers.base import Provider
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

    @field_validator("emotion", mode="before")
    @classmethod
    def _known_emotion(cls, value):
        value = str(value or "neutral").lower().strip()
        return value if value in EMOTIONS else "neutral"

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

Respond with ONLY a JSON object:
{{"passed": true/false, "issues": ["issue1", "issue2"], "safe_fallback": "", "emotion": "<emotion>"}}
If passed is false, provide a safe_fallback that redirects naturally in character.
"""

SAFE_FALLBACKS = {
    "out_of_scope": "I'm not sure what you mean. Perhaps we should talk about something else.",
    "meta_gaming": "How would I know that? That doesn't make sense to me.",
    "derail_attempt": "I think we should focus on the matter at hand.",
    "ooc_question": "That's a question for another time. Now, where were we?",
    "convincing_attempt": "I'll need to think about what you've said.",
    "in_character": "Let me think about that...",
}


class ResponseValidator:

    async def validate(
        self,
        character: Character,
        response: str,
        provider: Provider,
        intent: str = "in_character",
        strictness: int = 3,
    ) -> ValidationResult:
        """Check an NPC reply.  Strictness 1 skips the LLM check entirely; at
        strictness 5 a validator failure blocks the reply (fail closed)."""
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
            )},
        ]

        fail_closed = strictness >= 5
        try:
            parsed, _raw = await generate_json(
                provider, prompt, ValidationResult, max_tokens=400,
                task="validator",
            )
        except Exception as exc:
            logger.warning("Response validation failed: %s", exc)
            parsed = None
        if parsed is None:
            parsed = ValidationResult(passed=not fail_closed, issues=["validator unavailable"])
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
