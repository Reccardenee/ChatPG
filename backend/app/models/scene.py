import uuid

from sqlalchemy import Column, String, DateTime, JSON

from app.database import Base
from app.timeutil import utcnow


class Scene(Base):
    __tablename__ = "scenes"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    character_id = Column(String, nullable=False, index=True)
    character_ids = Column(JSON, default=list)
    name = Column(String, default="")
    description = Column(String, default="")
    status = Column(String, default="active")
    created_at = Column(DateTime, default=utcnow)
    ended_at = Column(DateTime, nullable=True)
