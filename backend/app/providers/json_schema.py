"""Helpers for turning a Pydantic JSON Schema into provider payloads.

The four reliability calls (intent, validation, convincing, extraction) all
define their contract as a Pydantic model.  Providers receive the emitted
schema instead of a prose description, so a malformed reply is a retry rather
than a silent ``None``.

Two normalisations matter:

- Pydantic emits ``$defs``/``$ref`` for nested models.  Not every provider or
  GBNF converter resolves local references, so ``inline_refs`` inlines them.
- OpenAI's strict structured-output mode requires ``additionalProperties:
  false`` and every property listed in ``required``.  Pydantic defaults make
  fields optional, so ``openai_strict_schema`` fills both in.
"""
from __future__ import annotations

from typing import Any


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of `schema` with local ``#/$defs`` refs inlined.

    Recursive models keep their ``$ref`` (none of the reliability models are
    recursive); everything else is expanded so the schema is self-contained.
    """
    defs = schema.get("$defs") or {}
    root = {key: value for key, value in schema.items() if key != "$defs"}
    resolving: set[str] = set()

    def resolve(node: Any) -> Any:
        if isinstance(node, list):
            return [resolve(item) for item in node]
        if not isinstance(node, dict):
            return node
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            name = ref.rsplit("/", 1)[-1]
            target = defs.get(name)
            if target is not None and name not in resolving:
                resolving.add(name)
                merged = resolve(target)
                resolving.discard(name)
                siblings = {
                    key: resolve(value)
                    for key, value in node.items()
                    if key != "$ref"
                }
                return {**merged, **siblings}
        return {key: resolve(value) for key, value in node.items()}

    return resolve(root)


def openai_strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Return the OpenAI structured-output variant of `schema`.

    Strict mode rejects ``default`` and requires every property to be listed in
    ``required`` with ``additionalProperties: false`` on every object.  The
    models fill their own defaults, so making the fields required is safe.
    """
    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        result = {
            key: walk(value)
            for key, value in node.items()
            if key != "default"
        }
        properties = result.get("properties")
        if isinstance(properties, dict):
            result["additionalProperties"] = False
            result["required"] = list(properties)
        return result

    return walk(schema)
