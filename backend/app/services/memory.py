from collections import deque
from typing import Optional
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.message import Message


class WorkingMemory:
    def __init__(self, max_messages: int = 20):
        self._stores: dict[str, deque] = {}
        self.max_messages = max_messages

    def create_session(self, session_id: str) -> None:
        if session_id not in self._stores:
            self._stores[session_id] = deque(maxlen=self.max_messages)

    def add_message(
        self, session_id: str, role: str, content: str,
        character_id: Optional[str] = None, scene_id: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> None:
        self.create_session(session_id)
        self._stores[session_id].append({
            "role": role,
            "content": content,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        if db is not None:
            from app.services.message import MessageService
            MessageService(db).add(
                session_id=session_id,
                role=role,
                content=content,
                character_id=character_id,
                scene_id=scene_id,
            )

    def get_history(self, session_id: str, n: Optional[int] = None) -> list[dict]:
        if session_id not in self._stores:
            return []
        messages = list(self._stores[session_id])
        if n:
            messages = messages[-n:]
        return messages

    def clear(self, session_id: str) -> None:
        if session_id in self._stores:
            del self._stores[session_id]

    def load_from_db(self, session_id: str, db: Session) -> None:
        """Load persisted messages from SQLite into in-memory store."""
        from app.services.message import MessageService
        messages = MessageService(db).get_session_messages(session_id)
        self.create_session(session_id)
        for msg in messages:
            self._stores[session_id].append({
                "role": msg.role,
                "content": msg.content,
                "timestamp": msg.created_at.isoformat() if msg.created_at else "",
            })


working_memory = WorkingMemory()
