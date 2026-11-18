"""Deterministic, scored speaker selection for multi-NPC scenes (P1-5).

The selector deliberately stays model-free: it runs before every generation and
must be fast, reproducible and explainable.  The score is a sum of named
components, and the winning component becomes the logged reason.  A future
LLM manager can replace this only after the deterministic baseline is measured.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

from app.models.character import Character
from app.services.lexical import content_terms, lexical_scores

logger = logging.getLogger(__name__)

# A hard address outranks every soft signal.  Full-name mentions outrank last
# speaker so "Bren, what do you think?" pulls Bren back even after Aric spoke.
TARGET_SCORE = 1000.0
TARGET_PARTIAL_SCORE = 900.0
FULL_NAME_SCORE = 200.0
NAME_WORD_SCORE = 80.0
LAST_SPEAKER_SCORE = 25.0
RECENT_SILENCE_MAX = 20.0
RELATIONSHIP_SCORE = 10.0
TOPIC_SCORE_MAX = 15.0

# Kept small and explicit: a persona string is context, not a second prompt.
_PERSONA_KEYS = (
    "description", "traits", "speech", "speech_style", "style_examples",
    "values", "knowledge", "goals", "goal",
)


def mentions(text: str, name: str) -> bool:
    """Whole-word, case-insensitive match ("Al" must not match "also")."""
    return bool(name) and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE) is not None


@dataclass(frozen=True)
class SpeakerDecision:
    """The selected character plus enough detail to explain and test it."""

    character: Character
    reason: str
    scores: dict[str, float]
    components: dict[str, dict[str, float]]


class SpeakerSelector:
    """Decides which NPC of a group scene answers a player message."""

    def decide(
        self,
        message: str,
        candidates: list[Character],
        target_npc: Optional[str] = None,
        last_speaker_id: Optional[str] = None,
        history: Optional[list[dict]] = None,
    ) -> Optional[Character]:
        decision = self.decide_detailed(
            message, candidates, target_npc, last_speaker_id, history=history,
        )
        return decision.character if decision else None

    def decide_detailed(
        self,
        message: str,
        candidates: list[Character],
        target_npc: Optional[str] = None,
        last_speaker_id: Optional[str] = None,
        history: Optional[list[dict]] = None,
    ) -> Optional[SpeakerDecision]:
        if not candidates:
            return None

        history = history or []
        if last_speaker_id is None:
            last_speaker_id = self._last_speaker(history)

        keys = [self._key(character, index) for index, character in enumerate(candidates)]
        components = {key: self._empty_components() for key in keys}

        target, target_is_exact = self._resolve_target(target_npc, candidates)
        if target is not None:
            components[self._key(target, candidates.index(target))]["target"] = (
                TARGET_SCORE if target_is_exact else TARGET_PARTIAL_SCORE
            )

        for index, character in enumerate(candidates):
            if mentions(message, character.name or ""):
                components[keys[index]]["name"] = FULL_NAME_SCORE

        by_word = [
            character for character in candidates
            if any(
                len(word) >= 3 and mentions(message, word)
                for word in (character.name or "").split()
            )
        ]
        if len(by_word) == 1:
            components[self._key(by_word[0], candidates.index(by_word[0]))]["name_word"] = (
                NAME_WORD_SCORE
            )

        if last_speaker_id is not None:
            for index, character in enumerate(candidates):
                if character.id == last_speaker_id:
                    components[keys[index]]["last_speaker"] = LAST_SPEAKER_SCORE

        silence = self._silence_scores(history, candidates)
        for index, character in enumerate(candidates):
            components[keys[index]]["silence"] = silence.get(keys[index], 0.0)

        for index, character in enumerate(candidates):
            if self._relationship_mention(message, character):
                components[keys[index]]["relationship"] = RELATIONSHIP_SCORE

        terms = content_terms(message)
        topic_scores = lexical_scores(
            [self._persona_text(character) for character in candidates],
            terms,
        )
        for index, score in enumerate(topic_scores):
            components[keys[index]]["topic"] = round(score * TOPIC_SCORE_MAX, 2)

        totals = {
            key: round(sum(parts.values()), 2)
            for key, parts in components.items()
        }
        best_index = max(
            range(len(candidates)),
            key=lambda index: (totals[keys[index]], -index),
        )
        best = candidates[best_index]
        reason = self._reason(components[keys[best_index]])

        logger.info(
            "Speaker selection: chosen=%s reason=%s scores=%s",
            best.name or best.id or "unknown",
            reason,
            {
                character.name or keys[index]: totals[keys[index]]
                for index, character in enumerate(candidates)
            },
        )
        logger.debug(
            "Speaker selection components: %s",
            {
                character.name or keys[index]: components[keys[index]]
                for index, character in enumerate(candidates)
            },
        )
        return SpeakerDecision(
            character=best,
            reason=reason,
            scores=totals,
            components=components,
        )

    @staticmethod
    def _empty_components() -> dict[str, float]:
        return {
            "target": 0.0,
            "name": 0.0,
            "name_word": 0.0,
            "last_speaker": 0.0,
            "silence": 0.0,
            "relationship": 0.0,
            "topic": 0.0,
        }

    @staticmethod
    def _key(character: Character, index: int) -> str:
        return character.id or f"candidate-{index}"

    @staticmethod
    def _last_speaker(history: list[dict]) -> Optional[str]:
        for message in reversed(history):
            if message.get("role") == "assistant" and message.get("character_id"):
                return str(message["character_id"])
        return None

    @staticmethod
    def _resolve_target(
        target_npc: Optional[str], candidates: list[Character],
    ) -> tuple[Optional[Character], bool]:
        """Return the addressed character and whether the match was exact."""
        if not target_npc:
            return None, False
        wanted = target_npc.strip().lower()
        for character in candidates:
            if character.id == target_npc or (character.name or "").strip().lower() == wanted:
                return character, True
        partial = [
            character for character in candidates
            if mentions(character.name or "", target_npc.strip())
        ]
        return (partial[0], False) if len(partial) == 1 else (None, False)

    @staticmethod
    def _silence_scores(
        history: list[dict], candidates: list[Character],
    ) -> dict[str, float]:
        """Turns since each candidate last spoke; never-spoke gets the cap."""
        assistant = [
            message for message in history
            if message.get("role") == "assistant" and message.get("character_id")
        ]
        if not assistant:
            return {}
        last_position: dict[str, int] = {}
        for position, message in enumerate(reversed(assistant)):
            character_id = str(message["character_id"])
            if character_id not in last_position:
                last_position[character_id] = position
        cap = min(RECENT_SILENCE_MAX, float(len(assistant)))
        scores: dict[str, float] = {}
        for index, character in enumerate(candidates):
            key = character.id or f"candidate-{index}"
            scores[key] = min(cap, float(last_position.get(key, len(assistant))))
        return scores

    @staticmethod
    def _relationship_mention(message: str, character: Character) -> bool:
        """True when the turn names someone this character has a relationship with."""
        personality = character.personality
        if not isinstance(personality, dict):
            return False
        relationships = personality.get("relationships")
        if isinstance(relationships, dict):
            terms = [str(key) for key in relationships if str(key).strip()]
        elif isinstance(relationships, (list, tuple, set)):
            terms = [str(item) for item in relationships if str(item).strip()]
        else:
            return False
        own_name = (character.name or "").strip()
        return any(
            term != own_name and mentions(message, term)
            for term in terms
        )

    @staticmethod
    def _persona_text(character: Character) -> str:
        parts = [
            character.name or "",
            character.race or "",
            character.character_class or "",
            character.alignment or "",
        ]
        personality = character.personality
        if isinstance(personality, dict):
            for key in _PERSONA_KEYS:
                value = personality.get(key)
                if isinstance(value, (list, tuple, set)):
                    parts.extend(str(item) for item in value)
                elif value:
                    parts.append(str(value))
        elif personality:
            parts.append(str(personality))
        scope = character.scope
        if isinstance(scope, dict):
            for value in scope.values():
                if isinstance(value, (list, tuple, set)):
                    parts.extend(str(item) for item in value)
                elif value:
                    parts.append(str(value))
        return " ".join(part for part in parts if part)

    @staticmethod
    def _reason(components: dict[str, float]) -> str:
        for key, label in (
            ("target", "explicit target"),
            ("name", "name mention"),
            ("name_word", "name-word mention"),
            ("last_speaker", "last speaker"),
            ("relationship", "relationship mention"),
            ("topic", "topic relevance"),
            ("silence", "recent silence"),
        ):
            if components.get(key, 0.0) > 0:
                return label
        return "scene order fallback"


speaker_selector = SpeakerSelector()
