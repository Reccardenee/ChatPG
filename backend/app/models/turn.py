from sqlalchemy import Column, ForeignKey, JSON, String

from app.database import Base


class ConversationTurn(Base):
    """A committed player message and its optional committed reply."""

    __tablename__ = "conversation_turns"

    id = Column(String, ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    requested_character_id = Column(String, nullable=True)
    speaker_reason = Column(String, nullable=False, default="")
    reply_id = Column(
        String, ForeignKey("messages.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        nullable=True, unique=True,
    )
    response_metadata = Column(JSON, nullable=True)
