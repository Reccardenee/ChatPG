import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.memory import Memory
from app.schemas.memory import MemoryEntry
from app.services.embeddings import embedding_service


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
    ) -> MemoryEntry:
        text = summary + " " + content
        vec = embedding_service.embed(text)
        entry_id = str(uuid.uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()

        if db is not None:
            mem = Memory(
                id=entry_id,
                character_id=character_id,
                session_id=session_id,
                scene_id=scene_id,
                memory_type=memory_type,
                importance=importance,
                summary=summary,
                content=content,
                embedding=json.dumps(vec),
            )
            db.add(mem)
            db.commit()

        return MemoryEntry(
            id=entry_id,
            character_id=character_id,
            scene_id=scene_id,
            memory_type=memory_type,
            importance=importance,
            summary=summary,
            content=content,
            timestamp=timestamp,
        )

    def get_memories(
        self,
        character_id: str,
        memory_type: Optional[str] = None,
        limit: int = 10,
        db: Optional[Session] = None,
    ) -> list[MemoryEntry]:
        if db is None:
            return []
        q = db.query(Memory).filter(Memory.character_id == character_id)
        if memory_type:
            q = q.filter(Memory.memory_type == memory_type)
        entries = q.order_by(Memory.importance.desc()).limit(limit).all()
        return [self._to_entry(m) for m in entries]

    def get_relevant(
        self,
        character_id: str,
        query: str = "",
        limit: int = 5,
        db: Optional[Session] = None,
    ) -> list[MemoryEntry]:
        if db is None:
            return []
        entries = db.query(Memory).filter(
            Memory.character_id == character_id
        ).all()

        if not entries:
            return []

        query_vec = embedding_service.embed(query) if query else None

        scored = []
        for mem in entries:
            score = mem.importance * 0.3
            if query_vec and mem.embedding:
                mem_vec = json.loads(mem.embedding)
                sim = embedding_service.similarity(query_vec, mem_vec)
                score += sim * 0.7
            scored.append((score, mem))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [self._to_entry(m) for _, m in scored[:limit]]

    def get_session_memories(
        self, character_id: str, session_id: str, db: Session
    ) -> list[MemoryEntry]:
        entries = db.query(Memory).filter(
            Memory.character_id == character_id,
            Memory.session_id == session_id,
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
        for key, value in kwargs.items():
            if hasattr(mem, key) and value is not None:
                setattr(mem, key, value)
        if "summary" in kwargs or "content" in kwargs:
            text = (kwargs.get("summary") or mem.summary) + " " + (kwargs.get("content") or mem.content or "")
            mem.embedding = json.dumps(embedding_service.embed(text))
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
            timestamp=mem.created_at.isoformat() if mem.created_at else "",
        )


vector_memory = VectorMemoryStore()
