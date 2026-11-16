import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional, Sequence

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.memory import Memory
from app.schemas.memory import MEMORY_TYPES, MemoryEntry
from app.services.embeddings import embedding_service
from app.timeutil import iso_utc, utcnow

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


@dataclass(frozen=True)
class RetrievalAssessment:
    """Quality verdict for one query against one character's memories."""

    top1: float
    margin: float
    count: int
    policy: str
    semantic: bool = True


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


def _naive_utc(value: datetime) -> datetime:
    """SQLite stores naive datetimes; compare in the same frame."""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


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
        source: str = "extraction",
        trust: str = "untrusted",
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
                source=source,
                trust=trust,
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
            source=source,
            trust=trust,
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
        scored, _ = self._score_all(character_id, query, db)
        return [self._to_entry(mem) for _, mem in scored[:max(0, limit)]]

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
        source: str = "extraction",
        trust: str = "untrusted",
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
            source=source,
            trust=trust,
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
            source=source,
            trust=trust,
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
        scored, _ = self._score_all(character_id, query, db, as_of=as_of)
        return [(self._to_entry(m), score) for score, m in scored[:limit]]

    def retrieve_for_prompt(
        self,
        character_id: str,
        query: str = "",
        session_id: Optional[str] = None,
        top_k: int = 5,
        threshold: float = 0.44,
        good_margin: float = 0.12,
        db: Optional[Session] = None,
    ) -> tuple[list[tuple[MemoryEntry, float]], RetrievalAssessment]:
        """Apply the P0-3 retrieval gate and return memories plus its verdict.

        Each memory is paired with its retrieval score (session memories added
        by the ambiguous policy keep their underlying score, which may be below
        the threshold). Policies:

        - good: keep every candidate at or above `threshold` (up to `top_k`)
        - ambiguous: keep the best 1-2 relevant memories, then recent session
          memories, deduplicated; if none cleared the threshold but one is
          distinctly ahead, keep that single weak-but-distinct leader
        - bad: keep nothing rather than padding the prompt with weak matches
        - degraded: keep the importance-ranked candidates (no query embedding)

        The caller owns the token budget; this method only decides relevance.
        """
        scored, semantic = self._score_all(character_id, query, db)
        candidates = [
            (self._to_entry(memory), score)
            for score, memory in scored[:max(0, top_k)]
        ]
        assessment = assess_retrieval(candidates, threshold, good_margin, semantic)

        if assessment.policy == POLICY_BAD:
            return [], assessment
        if assessment.policy == POLICY_DEGRADED:
            return candidates, assessment

        relevant = [(entry, score) for entry, score in candidates if score >= threshold]
        if assessment.policy == POLICY_GOOD:
            return relevant, assessment

        if not relevant and candidates:
            # Weak but distinct: keep the one leader, not the whole tail.
            relevant = candidates[:1]
        kept = relevant[:AMBIGUOUS_RELEVANT_LIMIT]
        seen = {entry.id for entry, _ in kept}
        score_by_id = {entry.id: score for entry, score in candidates}
        recent_added = 0
        if session_id:
            for entry in self.get_session_memories(character_id, session_id, db):
                if recent_added >= AMBIGUOUS_RECENT_LIMIT:
                    break
                if entry.id not in seen:
                    kept.append((entry, score_by_id.get(entry.id, 0.0)))
                    seen.add(entry.id)
                    recent_added += 1
        return kept, assessment

    def _score_all(
        self,
        character_id: str,
        query: str,
        db: Optional[Session],
        as_of: Optional[datetime] = None,
    ) -> tuple[list[tuple[float, Memory]], bool]:
        """Score every memory for `character_id`, sorted high score first.

        Reads the current view (`valid_to IS NULL`) by default. With `as_of`,
        reads the rows whose validity interval contained that instant instead.
        The boolean is False when relevance cannot be judged semantically: the
        query could not be embedded, or no memory has an embedding.
        """
        if db is None:
            return [], False
        q = db.query(Memory).filter(Memory.character_id == character_id)
        if as_of is None:
            q = q.filter(Memory.valid_to.is_(None))
        else:
            moment = _naive_utc(as_of)
            q = q.filter(
                or_(Memory.valid_from.is_(None), Memory.valid_from <= moment),
                or_(Memory.valid_to.is_(None), Memory.valid_to > moment),
            )
        entries = q.all()
        if not entries:
            return [], False

        query_vec = embedding_service.try_embed(query) if query else None
        semantic = query_vec is not None and any(mem.embedding for mem in entries)

        scored = []
        for mem in entries:
            score = mem.importance * 0.3
            if query_vec and mem.embedding:
                sim = embedding_service.similarity(query_vec, json.loads(mem.embedding))
                score += sim * 0.7
            scored.append((score, mem))

        scored.sort(key=lambda x: x[0], reverse=True)
        return scored, semantic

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
        for key in ("summary", "content", "importance", "memory_type"):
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
            source=mem.source or "unknown",
            trust=mem.trust or "untrusted",
        )


vector_memory = VectorMemoryStore()
