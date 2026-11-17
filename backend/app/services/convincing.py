import logging
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.models.character import Character
from app.providers.base import Provider
from app.schemas.guardrails import DEFAULT_GUARDRAILS, GuardrailsConfig
from app.services.guardrail_policy import sanitize_messages
from app.services.llm_json import generate_json, parse_model

logger = logging.getLogger(__name__)

OUTCOMES = ("accepted", "doubt", "dismissed")


class ConvincingResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["accepted", "doubt", "dismissed"] = "doubt"
    response_directive: str = ""
    belief_updated: bool = False

    @field_validator("outcome", mode="before")
    @classmethod
    def _known_outcome(cls, value):
        value = str(value or "").lower().strip()
        return value if value in OUTCOMES else "doubt"


CONVINCING_PROMPT = """You are a game master evaluating a convincing attempt.

NPC: {character_name}
Race: {race}
Class: {character_class}
Alignment: {alignment}
Personality: {personality_traits}

Player's convincing argument:
{message}

Evaluate:
1. PLAUSIBILITY — How believable is this claim within the established world?
2. EVIDENCE — Does the player provide reasoning or evidence?
3. NPC DISPOSITION — Given the NPC's personality and alignment, how receptive would they be?
4. TRUST — Consider the NPC's personality (gullible, skeptical, paranoid) toward the player.

{difficulty_note}

Respond with ONLY a JSON object:
{{"outcome": "accepted"|"doubt"|"dismissed", "response_directive": "<brief directive for NPC on how to respond>", "belief_updated": true/false}}

Outcomes:
- accepted: NPC finds the argument plausible and updates their belief
- doubt: NPC is unsure, may ask for more proof
- dismissed: NPC finds the claim implausible and politely disagrees
"""

DIFFICULTY_PROMPTS = {
    "easy": "The NPC is trusting and easily convinced. Low threshold for belief.",
    "medium": "The NPC is reasonably skeptical. Requires some evidence or reasoning.",
    "hard": "The NPC is highly skeptical. Requires strong evidence and logical reasoning.",
}


class ConvincingEngine:

    async def evaluate(
        self,
        character: Character,
        message: str,
        provider: Provider,
        difficulty: str = "medium",
        guardrails: Optional[GuardrailsConfig] = None,
    ) -> ConvincingResult:
        prompt = [
            {"role": "system", "content": CONVINCING_PROMPT.format(
                character_name=character.name,
                race=character.race or "unknown",
                character_class=character.character_class or "unknown",
                alignment=character.alignment or "neutral",
                personality_traits=str(character.personality or {}),
                message=message,
                difficulty_note=DIFFICULTY_PROMPTS.get(difficulty, DIFFICULTY_PROMPTS["medium"]),
            )},
        ]
        prompt, _findings = sanitize_messages(
            prompt,
            guardrails or DEFAULT_GUARDRAILS,
            side="input",
            character_name=character.name,
            stage="convincing",
        )

        try:
            result, raw = await generate_json(
                provider, prompt, ConvincingResult, max_tokens=300,
                task="convincing",
            )
        except Exception as exc:
            logger.warning("Convincing evaluation failed: %s", exc)
            return ConvincingResult(outcome="doubt", response_directive="Express uncertainty", belief_updated=False)
        return result or self._parse_text_fallback(raw)

    def _parse_response(self, response: str) -> ConvincingResult:
        return parse_model(response, ConvincingResult) or self._parse_text_fallback(response)

    @staticmethod
    def _parse_text_fallback(response: str) -> ConvincingResult:
        lowered = (response or "").lower()
        if re.search(r"(?<!not )\baccepted\b", lowered):
            return ConvincingResult(outcome="accepted")
        if re.search(r"(?<!not )\bdismiss(ed)?\b", lowered):
            return ConvincingResult(outcome="dismissed")
        return ConvincingResult(outcome="doubt")


convincing_engine = ConvincingEngine()
