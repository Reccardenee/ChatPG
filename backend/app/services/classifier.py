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

INTENTS = (
    "in_character",
    "convincing_attempt",
    "out_of_scope",
    "meta_gaming",
    "ooc_question",
    "derail_attempt",
)
Intent = Literal[
    "in_character", "convincing_attempt", "out_of_scope",
    "meta_gaming", "ooc_question", "derail_attempt",
]

DEFAULT_WORLD = "a fantasy roleplaying world"
DEFAULT_KNOWLEDGE = "events, people and places of their own world"


class IntentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Intent = "in_character"
    confidence: float = 0.5
    explanation: str = ""

    @field_validator("confidence", mode="before")
    @classmethod
    def _clamp(cls, value):
        try:
            return min(1.0, max(0.0, float(value)))
        except (TypeError, ValueError):
            return 0.5


CLASSIFICATION_PROMPT = """You are a game master assistant. Classify the following message to {character_name}.

World/Setting: {world_type}
Character knows about: {knowledge_focus}
Character personality: {personality}
{custom_rules}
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


def _as_text(value) -> str:
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return str(value) if value else ""


def scope_context(character: Character) -> tuple[str, str]:
    """World and knowledge description taken from the character's `scope`."""
    scope = character.scope if isinstance(character.scope, dict) else {}
    world = _as_text(scope.get("world_type") or scope.get("world") or scope.get("setting"))
    knowledge = _as_text(scope.get("knowledge_focus") or scope.get("knowledge") or scope.get("topics"))
    return world or DEFAULT_WORLD, knowledge or DEFAULT_KNOWLEDGE


def strictness_threshold(strictness: int) -> float:
    """Minimum classifier confidence needed to act on a blocking intent.

    Strictness 1 only blocks near-certain violations; 5 blocks on any signal.
    """
    level = min(5, max(1, int(strictness)))
    return round(1.1 - 0.2 * level, 2)


class IntentClassifier:

    async def classify(
        self,
        character: Character,
        message: str,
        provider: Provider,
        guardrails: Optional[GuardrailsConfig] = None,
    ) -> IntentResult:
        world, knowledge = scope_context(character)
        config = guardrails or DEFAULT_GUARDRAILS
        rules = config.custom_scope_rules
        custom_rules = ""
        if rules:
            custom_rules = "Additional scope rules:\n" + "\n".join(f"- {r}" for r in rules) + "\n"
        prompt = [
            {"role": "system", "content": CLASSIFICATION_PROMPT.format(
                character_name=character.name,
                world_type=world,
                knowledge_focus=knowledge,
                personality=str(character.personality or {}),
                custom_rules=custom_rules,
                message=message,
            )},
        ]
        prompt, _findings = sanitize_messages(
            prompt,
            config,
            side="input",
            character_name=character.name,
            stage="classifier",
        )

        try:
            result, raw = await generate_json(
                provider, prompt, IntentResult, max_tokens=200, task="classifier",
            )
        except Exception as exc:
            logger.warning("Intent classification failed: %s", exc)
            return IntentResult(intent="in_character", confidence=0.5, explanation="classification failed, defaulting")
        return result or self._parse_text_fallback(raw)

    def _parse_response(self, response: str) -> IntentResult:
        return parse_model(response, IntentResult) or self._parse_text_fallback(response)

    @staticmethod
    def _parse_text_fallback(response: str) -> IntentResult:
        # Only trust the free-text answer when it names exactly one intent;
        # "not in_character, it is derail_attempt" is ambiguous.
        lowered = (response or "").lower()
        found = {i for i in INTENTS if re.search(rf"\b{i}\b", lowered)}
        if len(found) == 1:
            return IntentResult(intent=found.pop(), confidence=0.6, explanation="parsed from text fallback")
        return IntentResult(intent="in_character", confidence=0.5, explanation="parse failed, defaulting")


intent_classifier = IntentClassifier()
