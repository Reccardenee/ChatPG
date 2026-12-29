import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Optional, Sequence

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import settings
from app.models.memory import Memory
from app.schemas.memory import MEMORY_TYPES, MemoryEntry
from app.services.embeddings import embedding_service
from app.services.vector_scoring import vector_scorer
from app.services.lexical import (
    content_terms,
    lexical_scores,
    proper_names,
    search_lexical,
)
from app.timeutil import iso_utc, naive_utc, utcnow

# Retrieval gate policies (P0-3). `degraded` is a safety valve: when the query
# cannot be embedded, there is no relevance signal to judge, so the old
# importance-ranked top-k behavior is kept instead of dropping every memory.
POLICY_GOOD = "good"
POLICY_AMBIGUOUS = "ambiguous"
POLICY_BAD = "bad"
POLICY_DEGRADED = "degraded"

# Ambiguous retrieval keeps the best memories plus a little recent session
# context. Both caps are small: ambiguity is not permission to pad the prompt.
AMBIGUOUS_RELEVANT_LIMIT = 2
AMBIGUOUS_RECENT_LIMIT = 2

# FTS5 candidate depth before reciprocal rank fusion. It bounds the BM25 query,
# not the final result count; recall@5 is all the prompt needs.
LEXICAL_CANDIDATE_LIMIT = 50

# Minimum IDF-weighted coverage (after squaring) for a memory to enter the
# lexical ranking. Without it, a single common word ("player") would give every
# row a lexical rank and RRF could displace a strong vector match with noise.
LEXICAL_MIN_SCORE = 0.05


@dataclass(frozen=True)
class RetrievalAssessment:
    """Quality verdict for one query against one character's memories."""

    top1: float
    margin: float
    count: int
    policy: str
    semantic: bool = True


@dataclass(frozen=True)
class MemoryMatch:
    """One ranked memory plus the signals that put it there.

    `score` is the gate relevance: the vector score, or the lexical coverage
    score when that is stronger. The component fields exist so evals and a
    debug view can answer "why this memory" without recomputing retrieval.
    """

    entry: MemoryEntry
    score: float
    vector_score: float = 0.0
    lexical_score: float = 0.0
    rrf: float = 0.0
    vector_rank: Optional[int] = None
    lexical_rank: Optional[int] = None


def assess_retrieval(
    scored: Sequence[tuple[Any, float]],
    threshold: float,
    good_margin: float,
    semantic: bool = True,
) -> RetrievalAssessment:
    """Classify a candidate set as good, ambiguous, bad or degraded.

    `scored` must be sorted high score first. `margin` is `top1` minus the
    lowest returned score, matching the top-1 vs top-k calibration data; with a
    single candidate it falls back to `top1` so a lone strong memory is not
    treated as a zero-margin tie.

    A set where no candidate clears the absolute threshold is still `ambiguous`
    when at least two candidates exist and the top-1 is distinctly ahead of the
    rest. That "weak but distinct" leader is kept as a single memory; a lone
    weak candidate has no separation evidence and stays `bad`.

    Thresholds are calibrated for `all-MiniLM-L6-v2` with the
    `0.3 * importance + 0.7 * cosine` score. Recalibrate on the retrieval
    golden set if the embedding model or score formula changes.
    """
    if not scored:
        return RetrievalAssessment(0.0, 0.0, 0, POLICY_BAD, semantic)

    top1 = scored[0][1]
    last = scored[-1][1]
    margin = top1 - last if len(scored) > 1 else top1
    count = sum(1 for _, score in scored if score >= threshold)

    if not semantic:
        return RetrievalAssessment(top1, margin, count, POLICY_DEGRADED)
    if count == 0:
        if len(scored) > 1 and margin >= good_margin:
            return RetrievalAssessment(top1, margin, 0, POLICY_AMBIGUOUS)
        return RetrievalAssessment(top1, margin, 0, POLICY_BAD)
    if margin < good_margin:
        return RetrievalAssessment(top1, margin, count, POLICY_AMBIGUOUS)
    return RetrievalAssessment(top1, margin, count, POLICY_GOOD)


def _normalize_type(memory_type: Optional[str]) -> str:
    return memory_type if memory_type in MEMORY_TYPES else "episodic"


def _clamp_importance(importance) -> float:
    try:
        return min(1.0, max(0.0, float(importance)))
    except (TypeError, ValueError):
        return 0.5


class VectorMemoryStore:

    def add_memory(
        self,
        character_id: str,
        summary: str,
        content: str = "",
        memory_type: str = "episodic",
        importance: float = 0.5,
        session_id: Optional[str] = None,
        scene_id: Optional[str] = None,
        db: Optional[Session] = None,
        embedding: Optional[list[float]] = None,
        source_message_id: Optional[str] = None,
        source_document_id: Optional[str] = None,
        source: str = "extraction",
        trust: str = "untrusted",
        secret: bool = False,
    ) -> MemoryEntry:
        vec = embedding if embedding is not None else embedding_service.try_embed(f"{summary} {content}".strip())
        entry_id = str(uuid.uuid4())
        created = utcnow()
        memory_type = _normalize_type(memory_type)
        importance = _clamp_importance(importance)

        if db is not None:
            db.add(Memory(
                id=entry_id,
                character_id=character_id,
                session_id=session_id,
                scene_id=scene_id,
                memory_type=memory_type,
                importance=importance,
                summary=summary,
                content=content,
                embedding=json.dumps(vec) if vec is not None else None,
                created_at=created,
                valid_from=created,
                source_message_id=source_message_id,
                source_document_id=source_document_id,
                source=source,
                trust=trust,
                secret=secret,
            ))
            db.commit()

        return MemoryEntry(
            id=entry_id,
            character_id=character_id,
            scene_id=scene_id,
            memory_type=memory_type,
            importance=importance,
            summary=summary,
            content=content,
            timestamp=iso_utc(created),
            valid_from=iso_utc(created),
            source_message_id=source_message_id,
            source_document_id=source_document_id,
            source=source,
            trust=trust,
            secret=secret,
        )

    def find_duplicate(
        self, character_id: str, embedding: Optional[list[float]], threshold: float, db: Session,
    ) -> Optional[Memory]:
        """Return a current memory whose embedding is at least `threshold` similar."""
        if embedding is None:
            return None
        rows = db.query(Memory).filter(
            Memory.character_id == character_id,
            Memory.valid_to.is_(None),
            Memory.embedding.isnot(None),
        ).all()
        for mem in rows:
            if embedding_service.similarity(embedding, json.loads(mem.embedding)) >= threshold:
                return mem
        return None

    def get_write_candidates(
        self,
        character_id: str,
        query: str,
        limit: int = 5,
        db: Optional[Session] = None,
    ) -> list[MemoryEntry]:
        """Current memories the extraction model may UPDATE or DELETE.

        Unlike the prompt gate, this does not drop weak candidates: a
        contradiction can share few words with the new exchange, so the write
        model should see the closest rows and decide explicitly.
        """
        if db is None:
            return []
        ranked, _ = self._rank_all(character_id, query, db)
        return [match.entry for match in ranked[:max(0, limit)]]

    def replace_memory(
        self,
        memory_id: str,
        *,
        character_id: str,
        summary: str,
        content: str = "",
        memory_type: str = "episodic",
        importance: float = 0.5,
        session_id: Optional[str] = None,
        scene_id: Optional[str] = None,
        db: Session,
        embedding: Optional[list[float]] = None,
        source_message_id: Optional[str] = None,
        source_document_id: Optional[str] = None,
        source: str = "extraction",
        trust: str = "untrusted",
        secret: Optional[bool] = None,
    ) -> Optional[MemoryEntry]:
        """Insert the merged fact and soft-close the row it replaces.

        The old row keeps its text but gets `valid_to` and `superseded_by`, so
        a bad update can be inspected or recovered instead of disappearing.
        Returns None when the target is missing, belongs to another character,
        or is already superseded.
        """
        old = db.query(Memory).filter(
            Memory.id == memory_id,
            Memory.character_id == character_id,
            Memory.valid_to.is_(None),
        ).first()
        if old is None:
            return None

        now = utcnow()
        entry_id = str(uuid.uuid4())
        # Preserve a manually marked secret when the extraction model replaces
        # the fact without an explicit secrecy decision.
        secret = bool(old.secret) if secret is None else bool(secret)
        memory_type = _normalize_type(memory_type)
        importance = _clamp_importance(importance)
        vec = embedding if embedding is not None else embedding_service.try_embed(
            f"{summary} {content}".strip()
        )
        db.add(Memory(
            id=entry_id,
            character_id=character_id,
            session_id=session_id,
            scene_id=scene_id,
            memory_type=memory_type,
            importance=importance,
            summary=summary,
            content=content,
            embedding=json.dumps(vec) if vec is not None else None,
            created_at=now,
            valid_from=now,
            source_message_id=source_message_id,
            source_document_id=source_document_id,
            source=source,
            trust=trust,
            secret=secret,
        ))
        old.valid_to = now
        old.superseded_by = entry_id
        db.commit()

        return MemoryEntry(
            id=entry_id,
            character_id=character_id,
            scene_id=scene_id,
            memory_type=memory_type,
            importance=importance,
            summary=summary,
            content=content,
            timestamp=iso_utc(now),
            valid_from=iso_utc(now),
            source_message_id=source_message_id,
            source_document_id=source_document_id,
            source=source,
            trust=trust,
            secret=secret,
        )

    def supersede_memory(self, memory_id: str, db: Session) -> Optional[MemoryEntry]:
        """Soft-delete a current memory without a replacement (DELETE decision)."""
        mem = db.query(Memory).filter(
            Memory.id == memory_id,
            Memory.valid_to.is_(None),
        ).first()
        if mem is None:
            return None
        mem.valid_to = utcnow()
        mem.superseded_by = None
        db.commit()
        db.refresh(mem)
        return self._to_entry(mem)

    def get_memories(
        self,
        character_id: str,
        memory_type: Optional[str] = None,
        limit: int = 10,
        db: Optional[Session] = None,
        query: str = "",
        offset: int = 0,
    ) -> list[MemoryEntry]:
        if db is None:
            return []
        q = db.query(Memory).filter(
            Memory.character_id == character_id,
            Memory.valid_to.is_(None),
        )
        if memory_type:
            q = q.filter(Memory.memory_type == memory_type)
        if query:
            like = f"%{query}%"
            q = q.filter(or_(Memory.summary.ilike(like), Memory.content.ilike(like)))
        entries = (
            q.order_by(Memory.importance.desc(), Memory.created_at.desc())
            .offset(offset).limit(limit).all()
        )
        return [self._to_entry(m) for m in entries]

    def count(self, db: Session, character_id: Optional[str] = None) -> int:
        q = db.query(Memory).filter(Memory.valid_to.is_(None))
        if character_id:
            q = q.filter(Memory.character_id == character_id)
        return q.count()

    def get_relevant(
        self,
        character_id: str,
        query: str = "",
        limit: int = 5,
        db: Optional[Session] = None,
        as_of: Optional[datetime] = None,
    ) -> list[MemoryEntry]:
        return [
            entry
            for entry, _ in self.get_relevant_scored(
                character_id=character_id, query=query, limit=limit, db=db, as_of=as_of,
            )
        ]

    def get_relevant_scored(
        self,
        character_id: str,
        query: str = "",
        limit: int = 5,
        db: Optional[Session] = None,
        as_of: Optional[datetime] = None,
    ) -> list[tuple[MemoryEntry, float]]:
        """Like `get_relevant`, but also returns the ranking score per memory.

        Read-only: the order and scoring formula are identical to `get_relevant`.
        Offline evals use the scores to inspect margins and gate decisions.
        `as_of` switches from the default current view to the facts valid at that
        instant, including rows later superseded.
        """
        return [
            (match.entry, match.score)
            for match in self.get_relevant_detailed(
                character_id=character_id, query=query, limit=limit, db=db, as_of=as_of,
            )
        ]

    def get_relevant_detailed(
        self,
        character_id: str,
        query: str = "",
        limit: int = 5,
        db: Optional[Session] = None,
        as_of: Optional[datetime] = None,
    ) -> list[MemoryMatch]:
        """Ranked memories plus the vector/lexical/RRF components behind them.

        The extra fields are for evals and debugging. The prompt path should use
        `retrieve_for_prompt`, which also applies the relevance gate.
        """
        ranked, _ = self._rank_all(character_id, query, db, as_of=as_of)
        return ranked[:max(0, limit)]

    def retrieve_for_prompt(
        self,
        character_id: str,
        query: str = "",
        session_id: Optional[str] = None,
        top_k: int = 5,
        threshold: float = 0.44,
        good_margin: float = 0.12,
        db: Optional[Session] = None,
        *,
        embed_query: Optional[Callable[[], Optional[list[float]]]] = None,
    ) -> tuple[list[tuple[MemoryEntry, float]], RetrievalAssessment]:
        """Apply the P0-3 retrieval gate and return memories plus its verdict.

        Each memory is paired with its gate relevance (session memories added
        by the ambiguous policy keep their underlying score, which may be below
        the threshold). Policies:

        - good: keep every candidate at or above `threshold` (up to `top_k`)
        - ambiguous: keep the best 1-2 relevant memories, then recent session
          memories, deduplicated; if none cleared the threshold but one is
          distinctly ahead, keep that single weak-but-distinct leader
        - bad: keep nothing rather than padding the prompt with weak matches
        - degraded: keep the ranked candidates (no relevance signal at all)

        The gate is evaluated on `score` (vector or lexical coverage), while
        `good` keeps the hybrid ranking order so exact-name hits stay first.
        The caller owns the token budget; this method only decides relevance.
        """
        ranked, semantic = self._rank_all(character_id, query, db, embed_query=embed_query)
        candidates = ranked[:max(0, top_k)]
        by_gate = sorted(candidates, key=lambda match: match.score, reverse=True)
        assessment = assess_retrieval(
            [(match.entry, match.score) for match in by_gate],
            threshold,
            good_margin,
            semantic,
        )

        if assessment.policy == POLICY_BAD:
            return [], assessment
        if assessment.policy == POLICY_DEGRADED:
            return [(match.entry, match.score) for match in candidates], assessment

        relevant = [match for match in by_gate if match.score >= threshold]
        if assessment.policy == POLICY_GOOD:
            relevant_ids = {match.entry.id for match in relevant}
            return [
                (match.entry, match.score)
                for match in candidates
                if match.entry.id in relevant_ids
            ], assessment

        if not relevant and by_gate:
            # Weak but distinct: keep the one leader, not the whole tail.
            relevant = by_gate[:1]
        kept = relevant[:AMBIGUOUS_RELEVANT_LIMIT]
        seen = {match.entry.id for match in kept}
        score_by_id = {match.entry.id: match.score for match in candidates}
        recent_added = 0
        if session_id:
            for entry in self.get_session_memories(character_id, session_id, db):
                if recent_added >= AMBIGUOUS_RECENT_LIMIT:
                    break
                if entry.id not in seen:
                    kept.append(MemoryMatch(entry=entry, score=score_by_id.get(entry.id, 0.0)))
                    seen.add(entry.id)
                    recent_added += 1
        return [(match.entry, match.score) for match in kept], assessment

    def _rank_all(
        self,
        character_id: str,
        query: str,
        db: Optional[Session],
        as_of: Optional[datetime] = None,
        *,
        embed_query: Optional[Callable[[], Optional[list[float]]]] = None,
    ) -> tuple[list[MemoryMatch], bool]:
        """Rank every memory for `character_id`, hybrid or vector-only.

        Reads the current view (`valid_to IS NULL`) by default. With `as_of`,
        reads the rows whose validity interval contained that instant instead.

        Ranking is reciprocal rank fusion of the vector order and the FTS5/BM25
        order when hybrid retrieval is enabled and the query has content terms.
        `MemoryMatch.score` stays the gate relevance (vector score or lexical
        coverage), so the P0-3 threshold and eval calibration remain meaningful.
        The boolean is False when neither signal can judge relevance: the query
        has no embedding and no content term matched.
        """
        if db is None:
            return [], False
        q = db.query(Memory).filter(Memory.character_id == character_id)
        if as_of is None:
            q = q.filter(Memory.valid_to.is_(None))
        else:
            moment = naive_utc(as_of)
            q = q.filter(
                or_(Memory.valid_from.is_(None), Memory.valid_from <= moment),
                or_(Memory.valid_to.is_(None), Memory.valid_to > moment),
            )
        entries = q.all()
        if not entries:
            return [], False

        query_vec = None
        if query:
            query_vec = embed_query() if embed_query is not None else embedding_service.try_embed(query)
        vector_scores: dict[str, float] = {}
        vector_signal = False
        cache_key = ("memory", character_id) if as_of is None else None
        similarities = vector_scorer.score(cache_key, query_vec, tuple(mem.embedding for mem in entries))
        for mem, similarity in zip(entries, similarities):
            score = mem.importance * 0.3
            if similarity is not None:
                score += similarity * 0.7
                vector_signal = True
            vector_scores[mem.id] = score

        terms = content_terms(query)
        names = proper_names(query)
        lexical = [0.0] * len(entries)
        if terms and settings.memory_hybrid_enabled:
            lexical = lexical_scores(
                [f"{mem.summary} {mem.content or ''}".strip() for mem in entries],
                terms,
                names,
                name_weight=settings.memory_name_weight,
            )
        by_id = {mem.id: index for index, mem in enumerate(entries)}
        lexical_rank: dict[str, int] = {}
        if any(score >= LEXICAL_MIN_SCORE for score in lexical):
            hits, fts_ok = search_lexical(
                db, character_id, query, limit=LEXICAL_CANDIDATE_LIMIT, as_of=as_of,
            )
            ranked_ids = [
                hit.memory_id
                for hit in hits
                if fts_ok and hit.memory_id in by_id
                and lexical[by_id[hit.memory_id]] >= LEXICAL_MIN_SCORE
            ]
            if not fts_ok:
                # No FTS5: the Python coverage order is still a lexical signal.
                ranked_ids = sorted(
                    (
                        mem.id for mem in entries
                        if lexical[by_id[mem.id]] >= LEXICAL_MIN_SCORE
                    ),
                    key=lambda memory_id: lexical[by_id[memory_id]],
                    reverse=True,
                )
            else:
                seen = set(ranked_ids)
                ranked_ids.extend(
                    entries[index].id
                    for index in sorted(
                        (
                            index for index, mem in enumerate(entries)
                            if mem.id not in seen
                            and lexical[index] >= LEXICAL_MIN_SCORE
                        ),
                        key=lambda index: lexical[index],
                        reverse=True,
                    )
                )
            lexical_rank = {
                memory_id: rank for rank, memory_id in enumerate(ranked_ids, 1)
            }

        vector_order = sorted(
            entries, key=lambda mem: vector_scores[mem.id], reverse=True
        )
        vector_rank = {
            mem.id: rank for rank, mem in enumerate(vector_order, 1)
        }
        use_hybrid = settings.memory_hybrid_enabled and bool(lexical_rank)
        rrf_k = max(1, settings.memory_rrf_k)

        matches: list[MemoryMatch] = []
        for mem in entries:
            index = by_id[mem.id]
            vector_score = vector_scores[mem.id]
            lexical_score = lexical[index] if use_hybrid else 0.0
            rrf = 0.0
            if use_hybrid:
                rrf = settings.memory_vector_weight / (rrf_k + vector_rank[mem.id])
                if mem.id in lexical_rank:
                    rrf += settings.memory_lexical_weight / (rrf_k + lexical_rank[mem.id])
            matches.append(MemoryMatch(
                entry=self._to_entry(mem),
                score=max(vector_score, lexical_score),
                vector_score=vector_score,
                lexical_score=lexical_score,
                rrf=rrf,
                vector_rank=vector_rank[mem.id],
                lexical_rank=lexical_rank.get(mem.id),
            ))

        if use_hybrid:
            matches.sort(key=lambda match: (match.rrf, match.score), reverse=True)
        else:
            matches.sort(key=lambda match: match.score, reverse=True)
        return matches, (vector_signal or bool(lexical_rank))

    def get_session_memories(
        self, character_id: str, session_id: str, db: Session
    ) -> list[MemoryEntry]:
        entries = db.query(Memory).filter(
            Memory.character_id == character_id,
            Memory.session_id == session_id,
            Memory.valid_to.is_(None),
        ).order_by(Memory.created_at.desc()).all()
        return [self._to_entry(m) for m in entries]

    def get_memory_by_id(self, memory_id: str, db: Session) -> Optional[MemoryEntry]:
        mem = db.query(Memory).filter(Memory.id == memory_id).first()
        if not mem:
            return None
        return self._to_entry(mem)

    def update_memory(self, memory_id: str, db: Session, **kwargs) -> Optional[MemoryEntry]:
        mem = db.query(Memory).filter(Memory.id == memory_id).first()
        if not mem:
            return None
        if kwargs.get("memory_type") is not None:
            kwargs["memory_type"] = _normalize_type(kwargs["memory_type"])
        if kwargs.get("importance") is not None:
            kwargs["importance"] = _clamp_importance(kwargs["importance"])
        for key in ("summary", "content", "importance", "memory_type", "secret"):
            if kwargs.get(key) is not None:
                setattr(mem, key, kwargs[key])
        if kwargs.get("summary") is not None or kwargs.get("content") is not None:
            text = f"{mem.summary} {mem.content or ''}".strip()
            vec = embedding_service.try_embed(text)
            mem.embedding = json.dumps(vec) if vec is not None else None
        db.commit()
        db.refresh(mem)
        return self._to_entry(mem)

    def delete_memory(self, memory_id: str, db: Session) -> bool:
        mem = db.query(Memory).filter(Memory.id == memory_id).first()
        if not mem:
            return False
        db.delete(mem)
        db.commit()
        return True

    def _to_entry(self, mem: Memory) -> MemoryEntry:
        return MemoryEntry(
            id=mem.id,
            character_id=mem.character_id,
            scene_id=mem.scene_id,
            memory_type=mem.memory_type,
            importance=mem.importance,
            summary=mem.summary,
            content=mem.content or "",
            timestamp=iso_utc(mem.created_at) or "",
            valid_from=iso_utc(mem.valid_from),
            valid_to=iso_utc(mem.valid_to),
            superseded_by=mem.superseded_by,
            source_message_id=mem.source_message_id,
            source_document_id=mem.source_document_id,
            source=mem.source or "unknown",
            trust=mem.trust or "untrusted",
            secret=bool(mem.secret),
        )


vector_memory = VectorMemoryStore()
