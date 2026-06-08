import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, DateTime, Text, Float

from app.database import Base


class Memory(Base):
    __tablename__ = "memories"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    character_id = Column(String, nullable=False, index=True)
    session_id = Column(String, nullable=True)
    scene_id = Column(String, nullable=True)
    memory_type = Column(String, nullable=False, default="episodic")
    importance = Column(Float, nullable=False, default=0.5)
    summary = Column(Text, nullable=False)
    content = Column(Text, default="")
    embedding = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
