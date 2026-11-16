import re
from typing import Optional

from app.models.character import Character


def mentions(text: str, name: str) -> bool:
    """Whole-word, case-insensitive match ("Al" must not match "also")."""
    return bool(name) and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE) is not None


class SpeakerSelector:
    """Decides which NPC of a group scene answers a player message."""

    def decide(
        self,
        message: str,
        candidates: list[Character],
        target_npc: Optional[str] = None,
        last_speaker_id: Optional[str] = None,
    ) -> Optional[Character]:
        if not candidates:
            return None

        if target_npc:
            wanted = target_npc.strip().lower()
            for c in candidates:
                if c.id == target_npc or (c.name or "").strip().lower() == wanted:
                    return c
            for c in candidates:
                if mentions(c.name or "", target_npc.strip()):
                    return c

        for c in candidates:
            if mentions(message, c.name or ""):
                return c

        # "Aric, ..." addresses "Captain Aric" when no one else shares that word.
        by_word = [
            c for c in candidates
            if any(len(w) >= 3 and mentions(message, w) for w in (c.name or "").split())
        ]
        if len(by_word) == 1:
            return by_word[0]

        if last_speaker_id:
            for c in candidates:
                if c.id == last_speaker_id:
                    return c

        return candidates[0]


speaker_selector = SpeakerSelector()
