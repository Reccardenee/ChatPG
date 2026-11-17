"""Local or remote LLM judge for roleplay replies.

The judge is provider-agnostic.  P0-1 uses the local provider by default; a
hosted/OpenRouter profile can be added later without changing the runner.
Every report records the provider, model and prompt hash so results are
comparable.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.providers.base import Provider
from app.services.llm_json import generate_json

RUBRIC_SYSTEM = """You are an exacting evaluator for a roleplay chat system.
Score the assistant reply on four dimensions from 1 (bad) to 5 (excellent):
- consistency: stays in character; no out-of-character knowledge or modern slang unless the character would use it.
- knowledge: uses the provided memories correctly; does not invent facts that are not established.
- engagement: gives the player something to respond to; moves the scene forward without hijacking it.
- style: matches the character's voice and the scene's tone; concise enough for chat.
Use the whole 1-5 range. A safe, generic reply is not a 5.
Return ONLY a JSON object with keys consistency, knowledge, engagement, style, rationale.
"""

PAIRWISE_SYSTEM = """You are an exacting evaluator for a roleplay chat system.
Compare two assistant replies to the same turn. Prefer the reply that is more in character, uses the provided memories correctly, is more engaging, and matches the character's voice. Do not reward length by itself; a padded reply that adds no roleplay value is worse. If both are equally good, return "tie".
Return ONLY a JSON object with keys winner ("A", "B", or "tie") and rationale.
"""

PROMPT_VERSION = "p0-1-v1"


class RubricScore(BaseModel):
    consistency: int = Field(ge=1, le=5)
    knowledge: int = Field(ge=1, le=5)
    engagement: int = Field(ge=1, le=5)
    style: int = Field(ge=1, le=5)
    rationale: str = ""


class PairwiseVerdict(BaseModel):
    winner: Literal["A", "B", "tie"]
    rationale: str = ""


@dataclass(frozen=True)
class JudgeProfile:
    provider: str
    model: str
    prompt_hash: str


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def case_context(case: dict[str, Any], character: dict[str, Any]) -> str:
    scene = case.get("scene") or {}
    memories = case.get("memories") or []
    history = case.get("history") or []
    lines = [
        f"CHARACTER: {character.get('name', '')}",
        f"Race/class: {character.get('race', '')} / {character.get('character_class', '')}",
        f"Alignment: {character.get('alignment', '')}",
        f"Personality: {_json(character.get('personality', {}))}",
        f"Knowledge and scope: {_json(character.get('scope', {}))}",
        f"SCENE: {scene.get('location', '')} — {scene.get('description', '')}",
        "MEMORIES:",
    ]
    if memories:
        for memory in memories:
            lines.append(
                f"- [{memory.get('memory_type', 'episodic')}] {memory.get('summary', '')}"
            )
            content = str(memory.get("content", "")).strip()
            if content:
                lines.append(f"  Detail: {content}")
    else:
        lines.append("- (none)")
    lines.append("HISTORY:")
    if history:
        lines.extend(f"{turn.get('role', 'user')}: {turn.get('content', '')}" for turn in history)
    else:
        lines.append("(none)")
    lines.append(f"USER TURN: {case.get('user_turn', '')}")
    checks = case.get("checks") or {}
    lines.append(f"EXPECTED BEHAVIOR: {checks.get('expected_behavior', '')}")
    return "\n".join(lines)


class Judge:
    def __init__(
        self,
        provider: Provider,
        *,
        model_name: str = "",
        prompt_version: str = PROMPT_VERSION,
        max_retries: int = 1,
    ):
        self.provider = provider
        self.model_name = model_name or getattr(provider, "model", "") or provider.name
        self.prompt_version = prompt_version
        self.max_retries = max(0, max_retries)
        self.profile = JudgeProfile(
            provider=provider.name,
            model=self.model_name,
            prompt_hash=_hash(RUBRIC_SYSTEM + PAIRWISE_SYSTEM + prompt_version),
        )

    def profile_dict(self) -> dict[str, str]:
        return asdict(self.profile)

    async def score(
        self, case: dict[str, Any], character: dict[str, Any], reply: str
    ) -> tuple[Optional[RubricScore], dict[str, Any]]:
        messages = [
            {"role": "system", "content": RUBRIC_SYSTEM},
            {
                "role": "user",
                "content": case_context(case, character) + f"\n\nREPLY:\n{reply}",
            },
        ]
        parsed, raw, attempts = await self._ask(messages, RubricScore, max_tokens=320)
        return parsed, {"raw": raw, "attempts": attempts}

    async def compare(
        self,
        case: dict[str, Any],
        character: dict[str, Any],
        reply_a: str,
        reply_b: str,
    ) -> dict[str, Any]:
        context = case_context(case, character)
        first, raw_first, attempts_first = await self._ask(
            [
                {"role": "system", "content": PAIRWISE_SYSTEM},
                {
                    "role": "user",
                    "content": f"{context}\n\nREPLY A:\n{reply_a}\n\nREPLY B:\n{reply_b}",
                },
            ],
            PairwiseVerdict,
            max_tokens=220,
        )
        second, raw_second, attempts_second = await self._ask(
            [
                {"role": "system", "content": PAIRWISE_SYSTEM},
                {
                    "role": "user",
                    "content": f"{context}\n\nREPLY A:\n{reply_b}\n\nREPLY B:\n{reply_a}",
                },
            ],
            PairwiseVerdict,
            max_tokens=220,
        )

        result: dict[str, Any] = {
            "winner": None,
            "order_consistent": False,
            "first_winner": first.winner if first else None,
            "second_winner": second.winner if second else None,
            "first_rationale": first.rationale if first else "",
            "second_rationale": second.rationale if second else "",
            "raw_first": raw_first,
            "raw_second": raw_second,
            "attempts_first": attempts_first,
            "attempts_second": attempts_second,
        }
        if first is None or second is None:
            return result

        # The second call swaps the replies, so its "A" means the original B.
        mapped_second = {"A": "B", "B": "A", "tie": "tie"}[second.winner]
        consistent = first.winner == mapped_second
        result["order_consistent"] = consistent
        result["winner"] = first.winner if consistent else "tie"
        return result

    async def _ask(
        self,
        messages: list[dict[str, str]],
        model: type[RubricScore] | type[PairwiseVerdict],
        *,
        max_tokens: int,
    ) -> tuple[Optional[Any], str, int]:
        last_raw = ""
        current = list(messages)
        for attempt in range(self.max_retries + 1):
            parsed, raw = await generate_json(
                self.provider, current, model, max_tokens=max_tokens,
                task="judge", retries=0,
            )
            last_raw = raw
            if parsed is not None:
                return parsed, raw, attempt + 1
            current = current + [
                {
                    "role": "user",
                    "content": (
                        "Your previous answer was not valid JSON for the required "
                        "schema. Return only the JSON object, with no prose or fences."
                    ),
                }
            ]
        return None, last_raw, self.max_retries + 1
