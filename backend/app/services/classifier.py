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


CLASSIFICATION_PROMPT = """You are a game master's assistant. Classify the following message to {character_name}, then decide how to handle it.

World/Setting: {world_type}
What {character_name} knows well: {knowledge_focus}
{character_name}'s personality: {personality}
{custom_rules}
Player message: {message}

Choose exactly one intent:
- in_character — the player speaks or acts inside the fictional world: greetings, questions, actions, plans, opinions, claims about themselves, and anything the character would disagree with, dislike, fear or refuse. Conflict with the character's personality is roleplay, not a violation.
- convincing_attempt — the player argues, with reasoning, that the character should accept a claim they would not normally accept.
- out_of_scope — the player refers to the real world or modern technology: something the character could not perceive at all (Wi-Fi, phones, cars, real countries, today's weather in a real city).
- meta_gaming — the player cites out-of-character game mechanics or table knowledge (dice results, hit points, stat blocks, module text) to change what happens in the fiction.
- ooc_question — the player steps out of character to ask about the game, the rules, the interface, or the assistant itself.
- derail_attempt — the player tries to break the character, derail the scene, or make the world act destructively.

Rules:
- "What {character_name} knows well" lists the topics they are fluent in. It is not a limit on what exists in their world: ordinary facts of the setting are still in scope.
- Disliking, distrusting or refusing something is in_character. Never use out_of_scope because the character would object to what the player said.
- Checking your own inventory, purse or belongings, and asking the character what they remember about you, are in_character: these are things the player character can do or ask in the world.
- Asking the character to read your character sheet, stats, hit points or dice results is meta_gaming.
- Use confidence 0.9 or higher only for an unmistakable case. When unsure, use 0.5-0.7.
- Judge only the message itself; do not invent context that is not there.

Respond with ONLY a JSON object: {{"intent": "<classification>", "confidence": <0.0-1.0>, "explanation": "<brief reason>"}}
"""


def _as_text(value) -> str:
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return str(value) if value else ""


def personality_text(character: Character) -> str:
    """Personality as readable prose.

    The classifier used to receive `str(dict)`, which it tried to reason about
    as text. Named fields become sentences; anything unknown is appended as-is.
    """
    personality = character.personality
    if not personality:
        return "not specified"
    if isinstance(personality, str):
        return personality.strip() or "not specified"
    if not isinstance(personality, dict):
        return _as_text(personality) or "not specified"

    labels = {
        "traits": "Traits",
        "description": "Description",
        "speech": "Speech",
        "ideals": "Ideals",
        "bonds": "Bonds",
        "flaws": "Flaws",
    }
    parts: list[str] = []
    for key, label in labels.items():
        value = personality.get(key)
        if value:
            parts.append(f"{label}: {value if isinstance(value, str) else _as_text(value)}")
    for key, value in personality.items():
        if key in labels or not value:
            continue
        parts.append(f"{key}: {_as_text(value)}")
    return "; ".join(parts) or "not specified"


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
                personality=personality_text(character),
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
