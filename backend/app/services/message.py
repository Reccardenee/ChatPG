from datetime import datetime
from typing import Optional

from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session, aliased

from app.models.message import Message
from app.models.turn import ConversationTurn


class MessageService:
    def __init__(self, db: Session):
        self.db = db

    def add(
        self, session_id: str, role: str, content: str, character_id: Optional[str] = None,
        scene_id: Optional[str] = None, message_id: Optional[str] = None,
    ) -> Message:
        msg = Message(
            id=message_id,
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

    def get(self, message_id: str) -> Optional[Message]:
        return self.db.get(Message, message_id)

    def get_session_messages(self, session_id: str, limit: Optional[int] = None) -> list[Message]:
        q = self.db.query(Message).filter(
            Message.session_id == session_id
        ).order_by(Message.created_at.asc(), Message.id.asc())
        if limit:
            q = q.limit(limit)
        return q.all()

    def get_scene_messages(self, scene_id: str) -> list[Message]:
        return self.db.query(Message).filter(
            Message.scene_id == scene_id
        ).order_by(Message.created_at.asc()).all()

    def get_recent_messages(self, session_id: str, limit: int) -> list[Message]:
        rows = self.db.query(Message).filter(Message.session_id == session_id).order_by(
            Message.created_at.desc(), Message.id.desc(),
        ).limit(limit).all()
        return rows[::-1]

    def last_scene_message(self, scene_id: str) -> Optional[Message]:
        return self.db.query(Message).filter(Message.scene_id == scene_id).order_by(
            Message.created_at.desc(), Message.id.desc(),
        ).first()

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

    def replace_last_reply(
        self, session_id: str, reply_id: str, old_content: str,
        content: str, character_id: str, scene_id: Optional[str], created_at: datetime,
        response_metadata: Optional[dict] = None,
    ) -> bool:
        """Update the reply only if it is still the session's most recent message."""
        latest = aliased(Message)
        latest_id = (
            select(latest.id).where(latest.session_id == session_id)
            .order_by(latest.created_at.desc(), latest.id.desc()).limit(1).scalar_subquery()
        )
        try:
            replaced = self.db.query(Message).filter(
                Message.id == reply_id, Message.session_id == session_id,
                Message.role == "assistant", Message.content == old_content,
                Message.id == latest_id,
            ).update(
                {
                    Message.content: content, Message.character_id: character_id,
                    Message.scene_id: scene_id, Message.created_at: created_at,
                },
                synchronize_session=False,
            )
            if replaced and response_metadata is not None:
                self.db.execute(update(ConversationTurn).where(
                    ConversationTurn.reply_id == reply_id,
                ).values(response_metadata=response_metadata))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return replaced == 1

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
            .order_by(Message.created_at.desc(), Message.id.desc())
            .first()
        )

    def first_message(self, session_id: str) -> Optional[Message]:
        return (
            self.db.query(Message)
            .filter(Message.session_id == session_id, Message.character_id.isnot(None))
            .order_by(Message.created_at.asc())
            .first()
        )
