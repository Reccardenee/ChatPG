"""Structured persona rendering for the character prompt (P1-1).

`Character` keeps its existing columns.  The optional persona keys below live in
the free-form `personality` JSON, so older characters and the raw-JSON editor
keep working without a migration:

- identity: `description`, `appearance`
- values: `traits`, `values`, `beliefs`, `ideals`
- drive: `goal` or `goals`
- style: `voice`/`speech`/`speech_style`, and `avoid`
- relationships: dict or list
- style exemplars: `style_examples`/`example_lines`/`examples` (first five)

Rendering labelled blocks separates *what the character knows* (`scope`) from
*how the character speaks* (`personality`).  Every block still goes through the
untrusted character-sheet wrapper; this module only formats the data.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from app.models.character import Character
from app.services.classifier import scope_context

DEFAULT_GOAL = "protect your own interests and beliefs in this scene"

_IDENTITY_KEYS = ("description", "summary", "bio", "background", "appearance")
_TRAIT_KEYS = ("traits",)
_VALUE_KEYS = ("values", "beliefs", "ideals", "principles")
_GOAL_KEYS = ("goal", "goals")
_SPEECH_KEYS = ("voice", "speech", "speech_style", "style", "way_of_speaking")
_AVOID_KEYS = ("avoid", "avoid_sounding_like")
_RELATIONSHIP_KEYS = ("relationships", "relations")
_EXAMPLE_KEYS = ("style_examples", "example_lines", "examples", "sample_lines")

MAX_STYLE_EXAMPLES = 5


def _items(value: Any) -> list[str]:
    """Normalize a JSON value into non-empty display strings."""
    if value is None or value == "":
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, dict):
        return [
            f"{key}: {item}" if item not in (None, "") else str(key)
            for key, item in value.items()
            if str(key).strip()
        ]
    return [str(value).strip()]


def _all(personality: dict, keys: tuple[str, ...]) -> list[str]:
    """Collect values from every listed alias, preserving order and uniqueness."""
    seen: list[str] = []
    for key in keys:
        for item in _items(personality.get(key)):
            if item not in seen:
                seen.append(item)
    return seen


def _scope_items(scope: dict, *keys: str) -> list[str]:
    for key in keys:
        items = _items(scope.get(key))
        if items:
            return items
    return []


def goal_text(character: Character) -> str:
    """Return a concrete goal for the speaking NPC, with a safe fallback."""
    personality = character.personality if isinstance(character.personality, dict) else {}
    goals = _all(personality, _GOAL_KEYS)
    return "; ".join(goals).strip() or DEFAULT_GOAL


@dataclass(frozen=True)
class PersonaProfile:
    """The renderable parts of a character's persona."""

    identity: list[str] = field(default_factory=list)
    description: list[str] = field(default_factory=list)
    traits: list[str] = field(default_factory=list)
    values: list[str] = field(default_factory=list)
    goal: str = DEFAULT_GOAL
    speech: list[str] = field(default_factory=list)
    avoid: list[str] = field(default_factory=list)
    world: str = ""
    knows: list[str] = field(default_factory=list)
    does_not_know: list[str] = field(default_factory=list)
    relationships: list[str] = field(default_factory=list)
    style_examples: list[str] = field(default_factory=list)
    other: list[tuple[str, str]] = field(default_factory=list)

    def render(self) -> str:
        """Render labelled blocks; empty sections are omitted."""
        lines: list[str] = list(self.identity)
        if self.description:
            lines += ["", "Description: " + self.description[0]]
            lines += [f"  {item}" for item in self.description[1:]]
        if self.traits:
            lines.append("Traits: " + "; ".join(self.traits))
        if self.values:
            lines.append("Values: " + "; ".join(self.values))
        lines.append(f"Goal: {self.goal}")

        if self.speech:
            lines += ["", "Speech style: " + "; ".join(self.speech)]
        if self.avoid:
            lines.append("Avoid sounding like: " + "; ".join(self.avoid))

        knowledge: list[str] = []
        if self.world:
            knowledge.append("World: " + self.world)
        if self.knows:
            knowledge.append("What you know: " + "; ".join(self.knows))
        if self.does_not_know:
            knowledge.append("What you do not know: " + "; ".join(self.does_not_know))
        if knowledge:
            lines += [""] + knowledge

        if self.relationships:
            lines += ["", "Relationships:"]
            lines += [f"- {item}" for item in self.relationships]

        if self.style_examples:
            lines += [
                "",
                "Example lines (style reference only; do not quote or repeat them):",
            ]
            lines += [f"- {item}" for item in self.style_examples]

        if self.other:
            lines += ["", "Other persona details:"]
            lines += [f"- {key}: {value}" for key, value in self.other]

        return "\n".join(lines).strip()


def build_persona_profile(character: Character) -> PersonaProfile:
    """Split the free-form personality/scope JSON into labelled sections."""
    raw = character.personality
    if isinstance(raw, dict):
        personality = raw
    elif isinstance(raw, (list, tuple, set)):
        personality = {"traits": list(raw)}
    elif raw:
        personality = {"description": str(raw)}
    else:
        personality = {}

    used = {
        *_IDENTITY_KEYS, *_TRAIT_KEYS, *_VALUE_KEYS, *_GOAL_KEYS,
        *_SPEECH_KEYS, *_AVOID_KEYS, *_RELATIONSHIP_KEYS, *_EXAMPLE_KEYS,
    }
    other = [
        (str(key), _format_other(value))
        for key, value in personality.items()
        if key not in used and value not in (None, "")
    ]

    scope = character.scope if isinstance(character.scope, dict) else {}
    world, knowledge = scope_context(character)
    knows = _scope_items(scope, "knowledge_focus", "knowledge", "topics") + _scope_items(
        scope, "knows"
    )
    knows = list(dict.fromkeys(knows))
    if not knows and knowledge:
        knows = [knowledge]
    does_not_know = list(dict.fromkeys(_scope_items(
        scope, "does_not_know", "doesnt_know", "does_not"
    )))

    return PersonaProfile(
        identity=[
            f"Name: {character.name or ''}",
            f"Race: {character.race or ''}",
            f"Class: {character.character_class or ''}",
            f"Alignment: {character.alignment or ''}",
        ],
        description=_all(personality, _IDENTITY_KEYS),
        traits=_all(personality, _TRAIT_KEYS),
        values=_all(personality, _VALUE_KEYS),
        goal=goal_text(character),
        speech=_all(personality, _SPEECH_KEYS),
        avoid=_all(personality, _AVOID_KEYS),
        world=world,
        knows=knows,
        does_not_know=does_not_know,
        relationships=_all(personality, _RELATIONSHIP_KEYS),
        style_examples=_all(personality, _EXAMPLE_KEYS)[:MAX_STYLE_EXAMPLES],
        other=other,
    )


def render_persona(character: Character) -> str:
    """The character-sheet body used by `build_prompt_stack`."""
    return build_persona_profile(character).render()


def _format_other(value: Any) -> str:
    """Render an unrecognized personality value compactly and readably."""
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple, set)):
        return "; ".join(str(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)
