"""Build Whisper's scene-aware initial prompt (P1-6).

Whisper treats `initial_prompt` as text that precedes the audio, so a short
list of character names, scene names and recent proper nouns biases the
decoder toward the spellings the roleplay actually uses.  The prompt is capped
because Whisper only conditions on the last ~224 tokens.

This module is pure except for `build_initial_prompt_from_context`, which reads
the character, scene and recent messages from the database.  A context lookup
failure never blocks speech recognition; the caller falls back to no prompt.
"""
from __future__ import annotations

import logging
import re
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.character import Character
from app.models.message import Message
from app.models.scene import Scene

logger = logging.getLogger(__name__)

PROMPT_PREFIX = "Roleplay dialogue. Names and places: "
DEFAULT_MAX_CHARS = 220
MAX_RECENT_MESSAGES = 8
MAX_CONTEXT_TERMS = 16

# Capitalized words that are usually sentence starts or pronouns, not names.
_STOPWORDS = frozenset(
    """
    a about after again all also an and another any are as at be because been
    before being but by can could did do does doing down during each even every
    few for from further had has have having he her here hers herself him
    himself his how i if in into is it its itself just let me more most my
    myself no nor not now of off on once only or other our ours ourselves out
    over own same she should so some such than that the their theirs them
    themselves then there these they this those through to too under until up
    very was we were what when where which while who whom why will with would
    you your yours yourself yourselves
    """.split()
)

_WORD_RE = re.compile(r"\b[A-Z][A-Za-z'’\-]{1,}\b")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def _clean(value: object) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip(" ,.;:!?\"'")


def _dedupe(values: Iterable[object]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = _clean(value)
        key = text.casefold()
        if not text or key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def extract_proper_nouns(text: str, limit: int = MAX_CONTEXT_TERMS) -> list[str]:
    """Return capitalized non-stopword tokens, in first-seen order.

    The first token of a sentence is skipped: it is capitalized by grammar, not
    because it is a name.  Explicit character and scene names are supplied
    separately, so a name that happens to open a sentence is still covered when
    it matters.  This is deliberately a heuristic: it finds names already
    spelled with a capital in scene text and recent turns.
    """
    found: list[str] = []
    for sentence in _SENTENCE_RE.split(text or ""):
        words = _WORD_RE.findall(sentence)
        if words and sentence.lstrip().startswith(words[0]):
            words = words[1:]
        found.extend(
            word for word in words
            if word.casefold() not in _STOPWORDS
        )
    return _dedupe(found)[:limit]


def build_initial_prompt(
    *,
    character_names: Iterable[object] = (),
    scene_name: object = "",
    scene_description: object = "",
    messages: Iterable[object] = (),
    terms: Iterable[object] = (),
    max_chars: Optional[int] = None,
    prefix: str = PROMPT_PREFIX,
) -> str:
    """Compose a bounded prompt from names, scene text and recent turns."""
    limit = settings.whisper_initial_prompt_max_chars if max_chars is None else max_chars
    if limit <= 0:
        return ""

    candidates: list[object] = []
    candidates.extend(character_names)
    candidates.append(scene_name)
    candidates.extend(terms)
    candidates.extend(extract_proper_nouns(str(scene_description or "")))
    for message in messages:
        content = message.get("content", "") if isinstance(message, dict) else message
        candidates.extend(extract_proper_nouns(str(content or "")))

    chosen = _dedupe(candidates)
    if not chosen:
        return ""

    if len(prefix) >= limit:
        return ""

    kept: list[str] = []
    for term in chosen:
        candidate = prefix + ", ".join(kept + [term]) + "."
        if len(candidate) > limit:
            break
        kept.append(term)
    if not kept:
        return ""
    return prefix + ", ".join(kept) + "."


def build_initial_prompt_from_context(
    db: Session,
    *,
    character_id: str = "",
    scene_id: str = "",
    session_id: str = "",
    max_chars: Optional[int] = None,
) -> str:
    """Read roleplay context and build the prompt; never raise to the caller."""
    try:
        character_names: list[str] = []
        scene: Optional[Scene] = None

        if scene_id:
            scene = db.query(Scene).filter(Scene.id == scene_id).first()
        if character_id:
            character = (
                db.query(Character).filter(Character.id == character_id).first()
            )
            if character is not None:
                character_names.append(character.name)
            if scene is None:
                scene = (
                    db.query(Scene)
                    .filter(
                        Scene.character_id == character_id,
                        Scene.status == "active",
                    )
                    .order_by(Scene.created_at.desc())
                    .first()
                )
        if scene is not None:
            scene_character_ids = [scene.character_id, *(scene.character_ids or [])]
            if scene_character_ids:
                rows = (
                    db.query(Character)
                    .filter(Character.id.in_([cid for cid in scene_character_ids if cid]))
                    .all()
                )
                by_id = {row.id: row.name for row in rows}
                character_names.extend(
                    by_id[cid] for cid in scene_character_ids
                    if cid in by_id and by_id[cid] not in character_names
                )

        messages: list[dict] = []
        if session_id:
            rows = (
                db.query(Message)
                .filter(Message.session_id == session_id)
                .order_by(Message.created_at.desc())
                .limit(MAX_RECENT_MESSAGES)
                .all()
            )
            messages = [
                {"role": row.role, "content": row.content}
                for row in reversed(rows)
            ]

        return build_initial_prompt(
            character_names=character_names,
            scene_name=scene.name if scene is not None else "",
            scene_description=scene.description if scene is not None else "",
            messages=messages,
            max_chars=max_chars,
        )
    except Exception:
        logger.warning("STT context lookup failed; using no initial prompt", exc_info=True)
        return ""
