from typing import Optional
from pydantic import BaseModel

from app.models.character import Character
from app.providers import get_provider
from app.providers.base import Provider


class ConvincingResult(BaseModel):
    outcome: str  # "accepted", "doubt", "dismissed"
    response_directive: str = ""
    belief_updated: bool = False


CONVINCING_PROMPT = """You are a game master evaluating a convincing attempt.

NPC: {character_name}
Race: {race}
Class: {character_class}
Alignment: {alignment}
Personality: {personality_traits}

Player's convincing argument:
{message}

Evaluate:
1. PLAUSIBILITY — How believable is this claim within the established fantasy world?
2. EVIDENCE — Does the player provide reasoning or evidence?
3. NPC DISPOSITION — Given the NPC's personality and alignment, how receptive would they be?
4. TRUST — Consider the NPC's personality (gullible, skeptical, paranoid) toward the player.

Respond with ONLY a JSON object:
{{"outcome": "accepted"|"doubt"|"dismissed", "response_directive": "<brief directive for NPC on how to respond>", "belief_updated": true/false}}

Outcomes:
- accepted: NPC finds the argument plausible and updates their belief
- doubt: NPC is unsure, may ask for more proof
- dismissed: NPC finds the claim implausible and politely disagrees
"""

# Default difficulty gives us a baseline
DIFFICULTY_PROMPTS = {
    "easy": "The NPC is trusting and easily convinced. Low threshold for belief.",
    "medium": "The NPC is reasonably skeptical. Requires some evidence or reasoning.",
    "hard": "The NPC is highly skeptical. Requires strong evidence and logical reasoning.",
}


class ConvincingEngine:

    def __init__(self, provider: Optional[Provider] = None):
        self.provider = provider or get_provider()

    async def evaluate(
        self,
        character: Character,
        message: str,
        difficulty: str = "medium",
    ) -> ConvincingResult:
        personality_str = str(character.personality or {})
        difficulty_note = DIFFICULTY_PROMPTS.get(difficulty, DIFFICULTY_PROMPTS["medium"])

        full_prompt = CONVINCING_PROMPT + "\n\n" + difficulty_note

        prompt = [
            {"role": "system", "content": full_prompt.format(
                character_name=character.name,
                race=character.race or "unknown",
                character_class=character.character_class or "unknown",
                alignment=character.alignment or "neutral",
                personality_traits=personality_str,
                message=message,
            )},
        ]

        try:
            response = await self.provider.generate(prompt)
            return self._parse_response(response)
        except Exception:
            return ConvincingResult(outcome="doubt", response_directive="Express uncertainty", belief_updated=False)

    def _parse_response(self, response: str) -> ConvincingResult:
        import json
        import re
        response = response.strip()
        response = re.sub(r'^```json\s*', '', response)
        response = re.sub(r'\s*```$', '', response)
        try:
            data = json.loads(response)
            outcome = data.get("outcome", "doubt")
            if outcome not in ("accepted", "doubt", "dismissed"):
                outcome = "doubt"
            return ConvincingResult(
                outcome=outcome,
                response_directive=data.get("response_directive", ""),
                belief_updated=bool(data.get("belief_updated", False)),
            )
        except (json.JSONDecodeError, ValueError):
            for keyword, outcome in [("accepted", "accepted"), ("dismiss", "dismissed")]:
                if keyword in response.lower():
                    return ConvincingResult(outcome=outcome, response_directive="", belief_updated=False)
            return ConvincingResult(outcome="doubt", response_directive="", belief_updated=False)


convincing_engine = ConvincingEngine()
