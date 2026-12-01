from typing import Optional

from pydantic import BaseModel, Field


class DocumentPreviewRequest(BaseModel):
    title: str = ""
    text: str = Field(min_length=1)


class DocumentCreateRequest(BaseModel):
    title: str = ""
    text: str = Field(min_length=1)
    secret: bool = False


class DocumentPreviewChunk(BaseModel):
    index: int
    locator: str
    text: str
    tokens: int


class DocumentPreviewResponse(BaseModel):
    title: str
    content_chars: int
    chunk_count: int
    chunks: list[DocumentPreviewChunk]


class DocumentChunkResponse(BaseModel):
    id: str
    chunk_index: int
    locator: str
    text: str
    created_at: str


class DocumentSourceResponse(BaseModel):
    id: str
    kind: str
    name: str
    mime_type: str
    byte_size: int
    sha256: str
    page_count: Optional[int] = None
    created_at: str


class DocumentSummary(BaseModel):
    id: str
    character_id: str
    title: str
    status: str
    source_kind: str
    source_name: str
    source_mime: str
    page_count: Optional[int] = None
    chunk_count: int
    content_chars: int
    secret: bool = False
    created_at: str


class DocumentDetail(DocumentSummary):
    """A summary plus the chunks and origin records needed by the preview UI."""

    chunks: list[DocumentChunkResponse]
    sources: list[DocumentSourceResponse]
