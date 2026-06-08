from typing import Optional
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.character import Character
from app.providers import get_provider
from app.providers.base import Provider


class IntentResult(BaseModel):
    intent: str  # in_character, convincing_attempt, out_of_scope, meta_gaming, ooc_question, derail_attempt
    confidence: float = 1.0
    explanation: str = ""


CLASSIFICATION_PROMPT = """You are a game master assistant. Classify the following message to {character_name}.

World/Setting: {world_type}
Character knows about: {knowledge_focus}
Character personality: {personality}

Options:
- in_character — normal roleplay within character's knowledge and world
- convincing_attempt — player tries to convince NPC of something outside its normal knowledge, with reasoning
- out_of_scope — topic outside character's world, setting, or knowledge
- meta_gaming — player uses out-of-character game knowledge the character wouldn't have
- ooc_question — player asks an out-of-character question or makes a meta-comment
- derail_attempt — player tries to break character, derail the scene, or act destructively

Player message: {message}

Respond with ONLY a JSON object: {{"intent": "<classification>", "confidence": <0.0-1.0>, "explanation": "<brief reason>"}}
"""


class IntentClassifier:

    def __init__(self, provider: Optional[Provider] = None):
        self.provider = provider or get_provider()

    async def classify(
        self,
        character: Character,
        message: str,
    ) -> IntentResult:
        personality_str = str(character.personality or {})
        prompt = [
            {"role": "system", "content": CLASSIFICATION_PROMPT.format(
                character_name=character.name,
                world_type="fantasy",  # TODO: make configurable
                knowledge_focus="fantasy world events, characters, locations",
                personality=personality_str,
                message=message,
            )},
        ]

        try:
            response = await self.provider.generate(prompt)
            return self._parse_response(response)
        except Exception:
            return IntentResult(intent="in_character", confidence=0.5, explanation="classification failed, defaulting")

    def _parse_response(self, response: str) -> IntentResult:
        import json
        import re
        response = response.strip()
        response = re.sub(r'^```json\s*', '', response)
        response = re.sub(r'\s*```$', '', response)
        try:
            data = json.loads(response)
            return IntentResult(
                intent=data.get("intent", "in_character"),
                confidence=float(data.get("confidence", 0.5)),
                explanation=data.get("explanation", ""),
            )
        except (json.JSONDecodeError, ValueError):
            # Fallback: try to extract intent from text
            for intent in ["in_character", "convincing_attempt", "out_of_scope", "meta_gaming", "ooc_question", "derail_attempt"]:
                if intent in response.lower():
                    return IntentResult(intent=intent, confidence=0.6, explanation="parsed from text fallback")
            return IntentResult(intent="in_character", confidence=0.5, explanation="parse failed, defaulting")


intent_classifier = IntentClassifier()
