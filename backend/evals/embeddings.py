"""Deterministic fake embeddings for offline smoke tests.

These are intentionally weak (bag of words).  They let the harness run without
downloading `all-MiniLM-L6-v2`, not replace the real embedding model.
"""
from __future__ import annotations

import hashlib
import math
import re

EMBED_DIM = 64


def fake_embed(text: str) -> list[float]:
    vector = [0.0] * EMBED_DIM
    for word in re.findall(r"\w+", text.lower()):
        bucket = int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBED_DIM
        vector[bucket] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]
