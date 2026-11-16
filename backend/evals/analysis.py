"""Cheap, deterministic reply features recorded with every judged case.

Length is the main confound in LLM-as-judge results: a prompt change that makes
replies longer can look better without being better.  These features make that
visible in the report.
"""
from __future__ import annotations

import re

_DIALOGUE_RE = re.compile(r'"([^"]*)"|“([^”]*)”')
_ACTION_RE = re.compile(r"\*([^*]+)\*")
_WORD_RE = re.compile(r"\w+")
_SENTENCE_RE = re.compile(r"[.!?]+")


def text_features(reply: str) -> dict[str, object]:
    dialogue_chars = sum(len(a or b) for a, b in _DIALOGUE_RE.findall(reply))
    action_chars = sum(len(match) for match in _ACTION_RE.findall(reply))
    chars = len(reply)
    return {
        "chars": chars,
        "words": len(_WORD_RE.findall(reply)),
        "sentences": len([part for part in _SENTENCE_RE.split(reply) if part.strip()]),
        "dialogue_chars": dialogue_chars,
        "action_chars": action_chars,
        "dialogue_share": round(dialogue_chars / chars, 3) if chars else 0.0,
        "dialogue_action_ratio": (
            round(dialogue_chars / action_chars, 3) if action_chars else None
        ),
    }
