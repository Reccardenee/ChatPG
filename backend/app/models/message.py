import uuid

from sqlalchemy import Column, String, DateTime, Index, Text

from app.database import Base
from app.timeutil import utcnow


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_session_order", "session_id", "created_at", "id"),)

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String, nullable=False, index=True)
    scene_id = Column(String, nullable=True)
    character_id = Column(String, nullable=True)
    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow)
