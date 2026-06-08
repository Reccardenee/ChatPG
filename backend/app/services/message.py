from typing import Optional
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.message import Message


class MessageService:
    def __init__(self, db: Session):
        self.db = db

    def add(self, session_id: str, role: str, content: str, character_id: Optional[str] = None, scene_id: Optional[str] = None) -> Message:
        msg = Message(
            session_id=session_id,
            role=role,
            content=content,
            character_id=character_id,
            scene_id=scene_id,
        )
        self.db.add(msg)
        self.db.commit()
        self.db.refresh(msg)
        return msg

    def get_session_messages(self, session_id: str, limit: Optional[int] = None) -> list[Message]:
        q = self.db.query(Message).filter(
            Message.session_id == session_id
        ).order_by(Message.created_at.asc())
        if limit:
            q = q.limit(limit)
        return q.all()

    def get_scene_messages(self, scene_id: str) -> list[Message]:
        return self.db.query(Message).filter(
            Message.scene_id == scene_id
        ).order_by(Message.created_at.asc()).all()
