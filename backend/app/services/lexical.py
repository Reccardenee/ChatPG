"""SQLite FTS5 lexical retrieval helpers (P1-7).

FTS5 is only a candidate finder here: it is fast at "which rows mention these
words", but its `bm25()` values are corpus-relative and very small on the small
per-character memory sets ARE uses. Relevance is therefore scored with an
IDF-weighted query-coverage model in Python, while FTS5 supplies the BM25
ordering used by reciprocal rank fusion.

The module deliberately knows nothing about the ORM so `database.py` can use the
DDL without importing models (and creating an import cycle).
"""
from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Sequence

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.timeutil import naive_utc

logger = logging.getLogger(__name__)

FTS_TABLE = "memories_fts"
FTS_TRIGGERS = ("memories_ai", "memories_ad", "memories_au")

TOKEN_RE = re.compile(r"\w+", re.UNICODE)
# Proper names are a capitalization signal, not a grammar parse. Question words
# at the start of a sentence are excluded; "Mirelle" at the start is kept.
# The rest of the token may be Unicode so accented names survive.
_PROPER_NAME_RE = re.compile(r"\b[A-Z][^\W\d_]{2,}\b", re.UNICODE)

# Function words and question frames add no retrieval signal. Negations are
# kept because "no longer trusts" is a different fact from "trusts".
STOPWORDS = frozenset({
    "a", "about", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "as", "at", "be", "been", "being", "but", "by", "can",
    "could", "did", "do", "does", "doing", "done", "for", "from", "get",
    "gets", "got", "had", "has", "have", "having", "he", "her", "here",
    "hers", "herself", "him", "himself", "his", "how", "i", "if", "in",
    "into", "is", "it", "its", "itself", "just", "know", "knows", "let",
    "like", "many", "may", "me", "might", "mine", "more", "most", "much",
    "must", "my", "myself", "name", "of", "on", "once", "only", "or",
    "other", "our", "ours", "ourselves", "out", "over", "own", "please",
    "said", "same", "say", "says", "she", "should", "so", "some", "still",
    "such", "tell", "than", "that", "the", "their", "theirs", "them",
    "themselves", "then", "there", "these", "they", "thing", "things",
    "think", "thinks", "this", "those", "through", "to", "too", "under",
    "until", "up", "us", "very", "want", "wants", "was", "way", "we",
    "well", "were", "what", "when", "where", "which", "while", "who",
    "whom", "whose", "why", "will", "with", "would", "you", "your",
    "yours", "yourself", "yourselves",
})

NEGATIONS = frozenset({"no", "not", "never", "none", "without", "cannot"})
QUESTION_WORDS = frozenset({
    "what", "who", "whom", "whose", "where", "when", "why", "how", "which",
    "do", "does", "did", "is", "are", "was", "were", "can", "could",
    "would", "should", "will", "shall", "may", "might", "must", "tell",
    "please",
})


@dataclass(frozen=True)
class LexicalHit:
    memory_id: str
    bm25: float


def content_terms(query: str) -> list[str]:
    """Lower-case content terms, de-duplicated in query order."""
    terms: list[str] = []
    seen: set[str] = set()
    for token in TOKEN_RE.findall(query.lower()):
        if token in seen:
            continue
        if token in NEGATIONS:
            terms.append(token)
            seen.add(token)
        elif len(token) >= 2 and token not in STOPWORDS:
            terms.append(token)
            seen.add(token)
    return terms


def proper_names(query: str) -> set[str]:
    """Capitalized words a query is probably asking about."""
    names: set[str] = set()
    for match in _PROPER_NAME_RE.finditer(query):
        word = match.group(0)
        if match.start() == 0 and word.lower() in QUESTION_WORDS:
            continue
        names.add(word.lower())
    return names


def _term_matches(term: str, token: str) -> bool:
    """Exact match, or a prefix match in either direction for longer words.

    FTS5's unicode61 tokenizer does not stem. `promise` must still find
    `promised`, and `childhood` must still find `child`.
    """
    if term == token:
        return True
    if len(term) >= 4 and token.startswith(term):
        return True
    if len(token) >= 4 and term.startswith(token):
        return True
    return False


def lexical_scores(
    texts: Sequence[str],
    terms: Sequence[str],
    names: frozenset[str] | set[str] = frozenset(),
    name_weight: float = 1.0,
) -> list[float]:
    """IDF-weighted query coverage per text, squared to punish partial matches.

    A two-term query that matches only one term should not clear a relevance
    gate calibrated for semantic similarity. Squaring turns 0.5 coverage into
    0.25 while leaving a full match at 1.0.
    """
    if not terms:
        return [0.0] * len(texts)
    doc_tokens = [set(TOKEN_RE.findall(text.lower())) for text in texts]
    count = max(1, len(doc_tokens))
    weights: dict[str, float] = {}
    for term in terms:
        df = sum(
            1 for tokens in doc_tokens
            if any(_term_matches(term, token) for token in tokens)
        )
        weight = math.log(1.0 + count / (1.0 + df))
        if term in names:
            weight *= max(1.0, name_weight)
        weights[term] = weight
    total = sum(weights.values()) or 1.0

    scores: list[float] = []
    for tokens in doc_tokens:
        matched = sum(
            weight for term, weight in weights.items()
            if any(_term_matches(term, token) for token in tokens)
        )
        coverage = min(1.0, matched / total)
        scores.append(coverage * coverage)
    return scores


def fts_match_query(terms: Sequence[str]) -> str:
    """Build a safe FTS5 query: every term is OR'ed, long terms use a prefix."""
    parts: list[str] = []
    for term in terms:
        cleaned = "".join(char for char in term.lower() if char.isalnum())
        if not cleaned:
            continue
        parts.append(f"{cleaned[:5]}*" if len(cleaned) >= 4 else cleaned)
    return " OR ".join(parts)


def fts_ready(db: Session) -> bool:
    """True when the FTS table exists on this connection's database."""
    try:
        db.execute(text(f"SELECT 1 FROM {FTS_TABLE} LIMIT 1"))
        return True
    except OperationalError:
        return False


def search_lexical(
    db: Session,
    character_id: str,
    query: str,
    limit: int = 20,
    as_of: Optional[datetime] = None,
) -> tuple[list[LexicalHit], bool]:
    """Return BM25-ordered FTS5 hits and whether FTS5 was usable.

    A missing FTS table is not an error: the caller falls back to scoring the
    character's rows in Python. `limit` bounds the lexical candidate list before
    reciprocal rank fusion, not the final result count.
    """
    terms = content_terms(query)
    if db is None or not terms or limit <= 0:
        return [], True
    if not fts_ready(db):
        return [], False

    match = fts_match_query(terms)
    if not match:
        return [], True
    params: dict[str, object] = {
        "match": match,
        "character_id": character_id,
        "limit": max(1, int(limit)),
    }
    clauses = [
        f"{FTS_TABLE} MATCH :match",
        "m.character_id = :character_id",
    ]
    if as_of is None:
        clauses.append("m.valid_to IS NULL")
    else:
        params["moment"] = naive_utc(as_of)
        clauses.append("(m.valid_from IS NULL OR m.valid_from <= :moment)")
        clauses.append("(m.valid_to IS NULL OR m.valid_to > :moment)")

    sql = (
        f"SELECT m.id AS id, bm25({FTS_TABLE}) AS score "
        f"FROM {FTS_TABLE} JOIN memories AS m ON m.rowid = {FTS_TABLE}.rowid "
        f"WHERE {' AND '.join(clauses)} "
        f"ORDER BY score ASC LIMIT :limit"
    )
    try:
        rows = db.execute(text(sql), params).all()
    except OperationalError:
        logger.warning("FTS5 retrieval failed; falling back to vector-only scoring", exc_info=True)
        return [], False
    return [LexicalHit(str(row.id), float(row.score)) for row in rows], True
