"""Helpers for asking an LLM for JSON and parsing what comes back.

Local models often wrap JSON in prose or Markdown fences, so parsing has to be
tolerant; validation happens through Pydantic models so that values such as
``"false"`` become real booleans instead of truthy strings.

Reliability calls pass the Pydantic model's JSON Schema to the provider (native
structured output where available), validate the reply, and retry once with
the validation error when the first attempt does not match.  `stats` keeps
per-task/per-provider counts of calls, retries and final failures so a broken
provider is visible instead of silently degrading to a default.
"""
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Optional, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import settings
from app.providers.base import Provider
from app.providers.json_schema import inline_refs

logger = logging.getLogger(__name__)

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


def response_schema_for(model: type[BaseModel]) -> dict[str, Any]:
    """Emit a self-contained JSON Schema for a Pydantic model."""
    return inline_refs(model.model_json_schema())


def parse_model_detailed(
    text: str, model: type[T],
) -> tuple[Optional[T], Optional[str]]:
    """Extract JSON from `text` and validate it, returning the error on failure."""
    data = extract_json(text)
    if not isinstance(data, dict):
        return None, "reply did not contain a JSON object"
    try:
        return model.model_validate(data), None
    except ValidationError as exc:
        return None, str(exc)


def parse_model(text: str, model: type[T]) -> Optional[T]:
    """Extract JSON from `text` and validate it as `model` (None on failure)."""
    parsed, _error = parse_model_detailed(text, model)
    return parsed


@dataclass
class JsonCallCounter:
    calls: int = 0
    retries: int = 0
    failures: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "calls": self.calls,
            "retries": self.retries,
            "failures": self.failures,
        }


class JsonCallStats:
    """In-process counters for schema-constrained calls.

    Keyed by task (`classifier`, `validator`, `convincing`, `extraction`,
    `judge`) and provider name.  `failures` counts final `None` results after
    the retry, not transient first-attempt misses.
    """

    def __init__(self) -> None:
        self._by_task: dict[str, dict[str, JsonCallCounter]] = {}

    def _counter(self, task: str, provider: str) -> JsonCallCounter:
        return self._by_task.setdefault(task, {}).setdefault(
            provider, JsonCallCounter()
        )

    def record_call(self, task: str, provider: str) -> None:
        self._counter(task, provider).calls += 1

    def record_retry(self, task: str, provider: str) -> None:
        self._counter(task, provider).retries += 1

    def record_failure(self, task: str, provider: str) -> None:
        self._counter(task, provider).failures += 1

    def snapshot(self) -> dict[str, dict[str, dict[str, int]]]:
        return {
            task: {
                provider: counter.as_dict()
                for provider, counter in sorted(providers.items())
            }
            for task, providers in sorted(self._by_task.items())
        }

    def reset(self) -> None:
        self._by_task.clear()


stats = JsonCallStats()


async def generate_json(
    provider: Provider,
    messages: list[dict],
    model: type[T],
    *,
    max_tokens: int = 512,
    task: str = "generic",
    retries: Optional[int] = None,
) -> tuple[Optional[T], str]:
    """Ask `provider` for a JSON object matching `model`.

    Returns (parsed model or None, last raw text).  Provider errors propagate so
    the caller decides whether to fail open or closed.  A validation failure is
    retried once at temperature 0 with the error and expected field names; the
    final failure is counted in `stats` and logged.
    """
    provider_name = getattr(provider, "name", "unknown")
    schema = response_schema_for(model) if settings.llm_json_schema_enabled else None
    field_names = list((model.model_json_schema().get("properties") or {}).keys())
    expected = ", ".join(field_names) or "(none)"

    current = list(messages)
    last_raw = ""
    last_error = ""
    retry_count = settings.llm_json_retries if retries is None else max(0, retries)
    attempts = 1 + retry_count
    for attempt in range(attempts):
        if attempt:
            stats.record_retry(task, provider_name)
            current = list(messages) + [{
                "role": "user",
                "content": (
                    "Your previous reply did not match the required JSON "
                    f"schema. Validation error: {last_error[:800]}\n"
                    f"Return only a JSON object with these fields: {expected}."
                ),
            }]
        stats.record_call(task, provider_name)
        last_raw = await provider.generate(
            current,
            max_tokens=max_tokens,
            temperature=0.0,
            json_mode=True,
            response_schema=schema,
            schema_name=model.__name__,
        )
        parsed, last_error = parse_model_detailed(last_raw, model)
        if parsed is not None:
            return parsed, last_raw
        last_error = last_error or "unknown validation error"

    stats.record_failure(task, provider_name)
    logger.warning(
        "JSON response failed validation for task=%s provider=%s after %d "
        "attempt(s): %s",
        task, provider_name, attempts, last_error,
    )
    return None, last_raw
