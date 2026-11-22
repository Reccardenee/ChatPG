"""Voice style presets and the inline tag vocabulary used by Piper TTS.

Piper has no SSML and no pitch control.  The best it can do locally is adjust
speaking rate, volume and the two noise parameters that make a voice sound more
or less expressive.  This module keeps that mapping in one place so the HTTP
contract, the character default and the prompt-visible vocabulary cannot drift.

Tags are deliberately small and bracketed: ``[whisper]``, ``[angry]`` and so
on.  A tag applies from its position until the next tag.  Tags are control
syntax, not speech: they are removed before synthesis, including unknown
bracketed words, so a stage direction like ``[laughs]`` is never read aloud.
Literal square brackets in spoken text are therefore not supported; that is an
acceptable trade for roleplay output, where brackets are annotations.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class InvalidStyleError(ValueError):
    pass


@dataclass(frozen=True)
class VoiceStyle:
    """Prosody offsets relative to the character's configured voice speed."""

    name: str
    speed: float = 1.0
    volume: float = 1.0
    noise_scale: float | None = None
    noise_w_scale: float | None = None


NEUTRAL = VoiceStyle("neutral")

# Keep this list small.  Every preset needs to be defensible with Piper's
# limited controls, and a large vocabulary invites the model to tag every line.
STYLES: dict[str, VoiceStyle] = {
    "neutral": NEUTRAL,
    "whisper": VoiceStyle(
        "whisper", speed=0.95, volume=0.55, noise_scale=0.45, noise_w_scale=0.6
    ),
    "soft": VoiceStyle(
        "soft", speed=0.95, volume=0.75, noise_scale=0.55, noise_w_scale=0.7
    ),
    "loud": VoiceStyle(
        "loud", speed=1.05, volume=1.25, noise_scale=0.75, noise_w_scale=0.9
    ),
    "excited": VoiceStyle(
        "excited", speed=1.15, volume=1.1, noise_scale=0.8, noise_w_scale=0.95
    ),
    "angry": VoiceStyle(
        "angry", speed=1.08, volume=1.2, noise_scale=0.85, noise_w_scale=1.0
    ),
    "sad": VoiceStyle(
        "sad", speed=0.85, volume=0.8, noise_scale=0.5, noise_w_scale=0.65
    ),
    "calm": VoiceStyle(
        "calm", speed=0.92, volume=0.9, noise_scale=0.5, noise_w_scale=0.7
    ),
}

STYLE_NAMES: tuple[str, ...] = tuple(STYLES)

_ALIASES = {
    "normal": "neutral",
    "quiet": "soft",
    "shout": "loud",
    "shouting": "loud",
    "happy": "excited",
    "mad": "angry",
    "tired": "sad",
}

_TAG_RE = re.compile(r"\[\s*([A-Za-z][A-Za-z0-9 _-]{0,24})\s*\]")


def _normalize_name(name: str | None) -> str:
    return re.sub(r"[\s_]+", "-", (name or "").strip().lower())


def resolve_style(name: str | None) -> VoiceStyle:
    """Return the preset for a request-level style, or raise for unknown names."""
    key = _normalize_name(name)
    if not key:
        return NEUTRAL
    key = _ALIASES.get(key, key)
    style = STYLES.get(key)
    if style is None:
        raise InvalidStyleError(
            f"Unknown voice style: {name!r}; expected one of {', '.join(STYLE_NAMES)}"
        )
    return style


def _tag_style(tag: str) -> VoiceStyle | None:
    key = _normalize_name(tag)
    key = _ALIASES.get(key, key)
    style = STYLES.get(key)
    if style is None:
        logger.debug("Ignoring unknown TTS style tag %r", tag)
    return style


@dataclass(frozen=True)
class SpeechSegment:
    text: str
    style: VoiceStyle


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_segments(text: str, default_style: str = "") -> list[SpeechSegment]:
    """Split text at style tags and strip the tags themselves.

    An unknown bracketed word is removed but does not change the active style.
    This keeps annotations out of the spoken audio without pretending to
    interpret every stage direction.
    """
    active = resolve_style(default_style)
    segments: list[SpeechSegment] = []
    cursor = 0
    for match in _TAG_RE.finditer(text or ""):
        chunk = _clean((text or "")[cursor : match.start()])
        if chunk:
            segments.append(SpeechSegment(chunk, active))
        tag_style = _tag_style(match.group(1))
        if tag_style is not None:
            active = tag_style
        cursor = match.end()
    tail = _clean((text or "")[cursor:])
    if tail:
        segments.append(SpeechSegment(tail, active))
    return segments
