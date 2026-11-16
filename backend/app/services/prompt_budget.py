"""Cheap, deterministic token accounting for prompt assembly.

P0-2 uses a character/4 estimate so budgeting works on every provider without
adding a tokenizer dependency. A real tokenizer can replace these functions
later; callers should not depend on the estimate matching a specific model.
"""
from typing import Iterable

# Role markers and separators cost a few tokens per chat message even when the
# content is empty. It is an estimate, like the character/4 rule itself.
MESSAGE_OVERHEAD_TOKENS = 4


def estimate_tokens(text: str) -> int:
    """Estimate tokens as roughly four characters per token."""
    return (len(text) + 3) // 4 if text else 0


def message_tokens(message: dict) -> int:
    """Estimated prompt cost of one chat message."""
    return MESSAGE_OVERHEAD_TOKENS + estimate_tokens(str(message.get("content", "")))


def prompt_tokens(messages: Iterable[dict]) -> int:
    """Estimated prompt cost of a full message list."""
    return sum(message_tokens(message) for message in messages)
