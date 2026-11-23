from typing import Literal, Optional

from pydantic import BaseModel, Field

MEMORY_TYPES = ("episodic", "semantic", "procedural")
MemoryType = Literal["episodic", "semantic", "procedural"]


class MemoryEntry(BaseModel):
    id: str
    character_id: str
    scene_id: Optional[str] = None
    memory_type: str
    importance: float
    summary: str
    content: str = ""
    timestamp: str
    # Validity metadata (P0-4); None on rows written before the upgrade until
    # `ensure_schema` backfills `valid_from`.
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None
    superseded_by: Optional[str] = None
    source_message_id: Optional[str] = None
    # Provenance (P1-7). Reserved for the later document/lorebook corpus; None
    # means the fact came from conversation extraction or a manual entry.
    source_document_id: Optional[str] = None
    # Provenance (P1-3). None on rows written before the upgrade until
    # `ensure_schema` backfills them.
    source: str = "unknown"
    trust: str = "untrusted"
    secret: bool = False


class MemoryCreate(BaseModel):
    summary: str = Field(min_length=1)
    content: str = ""
    memory_type: MemoryType = "semantic"
    importance: float = Field(0.5, ge=0.0, le=1.0)
    secret: bool = False


class MemoryUpdate(BaseModel):
    summary: Optional[str] = Field(None, min_length=1)
    content: Optional[str] = None
    memory_type: Optional[MemoryType] = None
    importance: Optional[float] = Field(None, ge=0.0, le=1.0)
    secret: Optional[bool] = None
