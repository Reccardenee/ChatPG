"""Explicit scene-beat termination for multi-NPC scenes (P1-5).

The current API generates one NPC reply per user message, so a beat is usually
one turn.  The tracker exists so a future bounded NPC-to-NPC loop has a single,
testable stop rule instead of an implicit "the model stopped talking" signal.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.config import settings

TerminationReason = Literal["", "question", "scene_change", "max_turns"]

# A question may be wrapped in quotes or followed by a closing parenthesis.
_QUESTION_END_RE = re.compile(r"\?\s*[\"'”’)\]]*\s*$")


@dataclass(frozen=True)
class BeatDecision:
    complete: bool
    reason: TerminationReason
    turns: int


@dataclass
class SceneBeat:
    """Count NPC turns and decide when the beat yields back to the player.

    `record` is intentionally deterministic: a scene-changing command is
    authoritative, a question addressed to the player yields immediately, and
    otherwise the beat ends at `max_turns`.  It does not try to infer intent
    from prose beyond a trailing question mark.
    """

    max_turns: int = 0
    turns: int = 0

    def __post_init__(self) -> None:
        if self.max_turns <= 0:
            self.max_turns = max(1, settings.scene_beat_max_turns)

    def record(self, reply: str, *, scene_changed: bool = False) -> BeatDecision:
        self.turns += 1
        if scene_changed:
            return BeatDecision(True, "scene_change", self.turns)
        if _QUESTION_END_RE.search(reply or ""):
            return BeatDecision(True, "question", self.turns)
        if self.turns >= self.max_turns:
            return BeatDecision(True, "max_turns", self.turns)
        return BeatDecision(False, "", self.turns)
