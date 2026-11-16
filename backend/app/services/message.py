from datetime import datetime
from typing import Optional

from sqlalchemy import desc, func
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

    def delete_last(self, session_id: str, role: Optional[str] = None) -> bool:
        q = self.db.query(Message).filter(Message.session_id == session_id)
        if role:
            q = q.filter(Message.role == role)
        msg = q.order_by(Message.created_at.desc()).first()
        if not msg:
            return False
        self.db.delete(msg)
        self.db.commit()
        return True

    def count(self) -> int:
        return self.db.query(Message).count()

    def recent_sessions(self, limit: int = 8) -> list[tuple[str, datetime, int]]:
        """(session_id, last activity, message count), most recent first."""
        updated = func.max(Message.created_at).label("updated")
        return (
            self.db.query(Message.session_id, updated, func.count(Message.id))
            .group_by(Message.session_id)
            .order_by(desc(updated))
            .limit(limit)
            .all()
        )

    def last_message(self, session_id: str) -> Optional[Message]:
        return (
            self.db.query(Message)
            .filter(Message.session_id == session_id)
            .order_by(Message.created_at.desc())
            .first()
        )

    def first_message(self, session_id: str) -> Optional[Message]:
        return (
            self.db.query(Message)
            .filter(Message.session_id == session_id, Message.character_id.isnot(None))
            .order_by(Message.created_at.asc())
            .first()
        )
