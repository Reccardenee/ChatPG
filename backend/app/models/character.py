import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, DateTime
from sqlalchemy import JSON

from app.database import Base


class Character(Base):
    __tablename__ = "characters"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)
    race = Column(String, default="")
    character_class = Column(String, default="")
    alignment = Column(String, default="")
    personality = Column(JSON, default=dict)
    scope = Column(JSON, default=dict)
    guardrails_config = Column(JSON, default=dict)
    voice_preset = Column(String, default="")
    voice_speed = Column(String, default="1.0")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
