"""Helpers for asking an LLM for JSON and parsing what comes back.

Local models often wrap JSON in prose or Markdown fences, so parsing has to be
tolerant; validation happens through Pydantic models so that values such as
``"false"`` become real booleans instead of truthy strings.
"""
import json
import re
from typing import Any, Optional, TypeVar

from pydantic import BaseModel, ValidationError

from app.providers.base import Provider

T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)


def _balanced_slice(text: str, start: int) -> Optional[str]:
    """Return the JSON object/array starting at text[start], honouring strings."""
    opener = text[start]
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_string = False
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


def extract_json(text: str) -> Any:
    """Best-effort extraction of the first JSON object or array in `text`.

    Returns the decoded value, or None when nothing parseable is found.
    """
    if not text:
        return None
    text = text.strip()
    candidates = [text]
    candidates.extend(m.group(1).strip() for m in _FENCE_RE.finditer(text))
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
    for i, ch in enumerate(text):
        if ch in "{[":
            chunk = _balanced_slice(text, i)
            if chunk is None:
                continue
            try:
                return json.loads(chunk)
            except json.JSONDecodeError:
                continue
    return None


def parse_model(text: str, model: type[T]) -> Optional[T]:
    """Extract JSON from `text` and validate it as `model` (None on failure)."""
    data = extract_json(text)
    if not isinstance(data, dict):
        return None
    try:
        return model.model_validate(data)
    except ValidationError:
        return None


async def generate_json(
    provider: Provider,
    messages: list[dict],
    model: type[T],
    *,
    max_tokens: int = 512,
) -> tuple[Optional[T], str]:
    """Ask `provider` for a JSON object matching `model`.

    Returns (parsed model or None, raw text).  Provider errors propagate so the
    caller decides whether to fail open or closed.
    """
    raw = await provider.generate(messages, max_tokens=max_tokens, temperature=0.0, json_mode=True)
    return parse_model(raw, model), raw
