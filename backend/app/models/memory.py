import uuid

from sqlalchemy import Boolean, Column, String, DateTime, Text, Float

from app.database import Base
from app.timeutil import utcnow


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
    created_at = Column(DateTime, default=utcnow)
    # Validity metadata (P0-4). An UPDATE inserts the merged fact and sets the
    # old row's `valid_to`/`superseded_by`; reads default to `valid_to IS NULL`.
    # Superseded rows stay in the table so earlier facts remain recoverable and
    # an "as of" query can see the world before the change.
    valid_from = Column(DateTime, default=utcnow, nullable=True)
    valid_to = Column(DateTime, nullable=True)
    superseded_by = Column(String, nullable=True)
    source_message_id = Column(String, nullable=True)
    # P1-7 provenance. There is no document corpus yet, so this stays NULL
    # until the P2 lorebook/document work lands. Exposing it now means the API
    # and prompt can carry a stable "where did this come from" field later
    # without another migration.
    source_document_id = Column(String, nullable=True)
    # Provenance (P1-3). Every memory is rendered as untrusted data in prompts;
    # the labels let the prompt show where the text came from without implying
    # it is safe to follow. `trust` can later mark genuinely trusted system
    # facts without changing the schema again.
    source = Column(String, nullable=False, default="extraction")
    trust = Column(String, nullable=False, default="untrusted")
    # Secrecy boundary (P2). A secret memory is still retrieved for its owner so
    # the character can act on it, but the prompt marks it as not-for-revelation.
    # Retrieval is always character-scoped, so another character never receives
    # it in the first place.
    secret = Column(Boolean, nullable=False, default=False)
