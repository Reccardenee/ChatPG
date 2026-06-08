from typing import Optional
from pydantic import BaseModel

from app.models.character import Character
from app.providers import get_provider
from app.providers.base import Provider


class ValidationResult(BaseModel):
    passed: bool
    issues: list[str] = []
    safe_fallback: str = ""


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

Respond with ONLY a JSON object:
{{"passed": true/false, "issues": ["issue1", "issue2"], "safe_fallback": ""}}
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

    def __init__(self, provider: Optional[Provider] = None):
        self.provider = provider or get_provider()

    async def validate(
        self,
        character: Character,
        response: str,
        intent: str = "in_character",
    ) -> ValidationResult:
        personality_str = str(character.personality or {})
        prompt = [
            {"role": "system", "content": VALIDATION_PROMPT.format(
                character_name=character.name,
                race=character.race or "unknown",
                character_class=character.character_class or "unknown",
                alignment=character.alignment or "neutral",
                personality=personality_str,
                intent=intent,
                response=response,
            )},
        ]

        try:
            result = await self.provider.generate(prompt)
            parsed = self._parse_response(result)
            if not parsed.passed and not parsed.safe_fallback:
                parsed.safe_fallback = SAFE_FALLBACKS.get(intent, SAFE_FALLBACKS["in_character"])
            return parsed
        except Exception:
            return ValidationResult(passed=True, issues=[], safe_fallback="")

    def _parse_response(self, response: str) -> ValidationResult:
        import json
        import re
        response = response.strip()
        response = re.sub(r'^```json\s*', '', response)
        response = re.sub(r'\s*```$', '', response)
        try:
            data = json.loads(response)
            return ValidationResult(
                passed=bool(data.get("passed", True)),
                issues=data.get("issues", []),
                safe_fallback=data.get("safe_fallback", ""),
            )
        except (json.JSONDecodeError, ValueError):
            return ValidationResult(passed=True, issues=["parse failed, defaulting to pass"])

    def get_fallback(self, intent: str) -> str:
        return SAFE_FALLBACKS.get(intent, SAFE_FALLBACKS["in_character"])


response_validator = ResponseValidator()
