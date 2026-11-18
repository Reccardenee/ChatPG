"""Word and name error rates for the voice eval (standard library only).

WER is the classic word-level Levenshtein distance divided by the reference
length.  Name error rate is deliberately simpler: each labeled name is either
recoverable from the hypothesis or it is not.  Both sides are lowercased and
stripped of punctuation, so casing and punctuation never decide a match.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Sequence

_WORD_RE = re.compile(r"[a-z0-9]+")


def normalize_words(text: str) -> list[str]:
    # Apostrophes are punctuation, not word content: "don't" and "dont"
    # should not differ, and the same applies to names such as "O'Brien".
    cleaned = (text or "").lower().replace("'", "").replace("’", "")
    return _WORD_RE.findall(cleaned)


def normalize_text(text: str) -> str:
    return " ".join(normalize_words(text))


@dataclass(frozen=True)
class ErrorRate:
    substitutions: int
    deletions: int
    insertions: int
    total: int
    rate: float

    @property
    def errors(self) -> int:
        return self.substitutions + self.deletions + self.insertions


def _align(reference: Sequence[str], hypothesis: Sequence[str]) -> ErrorRate:
    """Levenshtein alignment with operation counts."""
    rows = len(reference) + 1
    cols = len(hypothesis) + 1
    # Each cell stores (cost, substitutions, deletions, insertions).
    table: list[list[tuple[int, int, int, int]]] = [
        [(0, 0, 0, 0) for _ in range(cols)] for _ in range(rows)
    ]
    for i in range(1, rows):
        table[i][0] = (i, 0, i, 0)
    for j in range(1, cols):
        table[0][j] = (j, 0, 0, j)

    for i in range(1, rows):
        for j in range(1, cols):
            if reference[i - 1] == hypothesis[j - 1]:
                table[i][j] = table[i - 1][j - 1]
                continue
            options = (
                (
                    table[i - 1][j - 1][0] + 1,
                    table[i - 1][j - 1][1] + 1,
                    table[i - 1][j - 1][2],
                    table[i - 1][j - 1][3],
                ),
                (
                    table[i - 1][j][0] + 1,
                    table[i - 1][j][1],
                    table[i - 1][j][2] + 1,
                    table[i - 1][j][3],
                ),
                (
                    table[i][j - 1][0] + 1,
                    table[i][j - 1][1],
                    table[i][j - 1][2],
                    table[i][j - 1][3] + 1,
                ),
            )
            table[i][j] = min(options, key=lambda item: item[0])

    cost, substitutions, deletions, insertions = table[-1][-1]
    total = len(reference)
    rate = cost / total if total else (0.0 if not hypothesis else 1.0)
    return ErrorRate(substitutions, deletions, insertions, total, rate)


def word_error_rate(reference: str, hypothesis: str) -> ErrorRate:
    return _align(normalize_words(reference), normalize_words(hypothesis))


@dataclass(frozen=True)
class NameResult:
    names: tuple[str, ...]
    missing: tuple[str, ...]

    @property
    def recovered(self) -> int:
        return len(self.names) - len(self.missing)

    @property
    def total(self) -> int:
        return len(self.names)

    @property
    def rate(self) -> float:
        return len(self.missing) / self.total if self.total else 0.0


def missing_names(names: Iterable[str], hypothesis: str) -> NameResult:
    labeled = tuple(dict.fromkeys(name.strip() for name in names if name.strip()))
    hypothesis_text = " " + normalize_text(hypothesis) + " "
    missing: list[str] = []
    for name in labeled:
        normalized = normalize_text(name)
        if not normalized:
            continue
        if f" {normalized} " not in hypothesis_text:
            missing.append(name)
    return NameResult(labeled, tuple(missing))
