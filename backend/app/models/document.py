import uuid

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text

from app.database import Base
from app.timeutil import utcnow


class Document(Base):
    """A character-scoped reference document (lorebook, setting notes, PDF).

    `content` keeps the extracted plain text so the document can be re-previewed
    or re-ingested without the original file. Chunks are the retrieval units and
    carry an embedding; `source_*` duplicates the small amount of provenance the
    list view needs, while `DocumentSource` keeps the full origin record.
    """

    __tablename__ = "documents"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    character_id = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False, default="")
    content_chars = Column(Integer, nullable=False, default=0)
    chunk_count = Column(Integer, nullable=False, default=0)
    status = Column(String, nullable=False, default="ready")
    source_kind = Column(String, nullable=False, default="paste")
    source_name = Column(String, nullable=False, default="")
    source_mime = Column(String, nullable=False, default="")
    page_count = Column(Integer, nullable=True)
    # A secret document is still retrieved for its owner, but the prompt labels
    # it [private] so the character can rely on it without reciting it.
    secret = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=utcnow)


class DocumentChunk(Base):
    """One embedded retrieval unit, with a human-readable locator."""

    __tablename__ = "document_chunks"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = Column(String, nullable=False, index=True)
    character_id = Column(String, nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False, default=0)
    locator = Column(String, nullable=False, default="")
    text = Column(Text, nullable=False)
    embedding = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class DocumentSource(Base):
    """Immutable origin metadata for an ingested document."""

    __tablename__ = "document_sources"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = Column(String, nullable=False, index=True)
    kind = Column(String, nullable=False, default="paste")
    name = Column(String, nullable=False, default="")
    mime_type = Column(String, nullable=False, default="")
    byte_size = Column(Integer, nullable=False, default=0)
    sha256 = Column(String, nullable=False, default="")
    page_count = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow)
