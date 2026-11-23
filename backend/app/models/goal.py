import uuid

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String

from app.database import Base
from app.timeutil import utcnow


class CharacterGoal(Base):
    """A persistent or scene-local objective for one character.

    `scene_id` is null for goals that survive across scenes. Scene-local goals
    are deleted with their scene; persistent goals are character state.
    """

    __tablename__ = "character_goals"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    character_id = Column(String, nullable=False, index=True)
    scene_id = Column(String, ForeignKey("scenes.id", ondelete="CASCADE"), nullable=True, index=True)
    text = Column(String, nullable=False)
    priority = Column(String, default="normal")
    secret = Column(Boolean, default=True)
    status = Column(String, default="active")
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
