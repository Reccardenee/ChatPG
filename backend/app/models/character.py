import uuid

from sqlalchemy import Column, String, DateTime, Float
from sqlalchemy import JSON

from app.database import Base
from app.timeutil import utcnow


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
    voice_speed = Column(Float, default=1.0)
    voice_style = Column(String, default="")
    created_at = Column(DateTime, default=utcnow)
