"""Character-scoped document ingestion and lorebook retrieval (P2).

A document is extracted text plus embedded chunks. It is deliberately separate
from `memories`: conversation extraction writes facts, while a document is a
reference source with its own provenance and delete lifecycle. Retrieval scores
chunks with the same vector/lexical signals as memories but keeps them in a
separate prompt block, so the calibrated memory gate is unaffected.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.document import Document, DocumentChunk, DocumentSource
from app.schemas.document import (
    DocumentChunkResponse,
    DocumentDetail,
    DocumentPreviewChunk,
    DocumentPreviewResponse,
    DocumentSourceResponse,
    DocumentSummary,
)
from app.services.embeddings import embedding_service
from app.services.vector_scoring import vector_scorer
from app.services.lexical import content_terms, lexical_scores, proper_names
from app.timeutil import iso_utc, utcnow

logger = logging.getLogger(__name__)

MAX_CHUNKS_PER_DOCUMENT = 2
CHUNK_LOCATOR_PREFIX = "chars"


class DocumentError(ValueError):
    """The supplied text or file cannot be turned into a document."""


class UnsupportedDocument(DocumentError):
    """The file type is not supported by the extractor."""


@dataclass(frozen=True)
class ChunkDraft:
    text: str
    locator: str


@dataclass(frozen=True)
class ExtractedContent:
    text: str
    page_texts: Optional[list[str]] = None
    page_count: Optional[int] = None


@dataclass(frozen=True)
class DocumentMatch:
    """One retrieved chunk with the provenance the prompt must expose."""

    chunk: DocumentChunk
    document_title: str
    source_name: str
    score: float
    vector_score: float = 0.0
    lexical_score: float = 0.0
    secret: bool = False


def chunk_text(text: str, max_chars: int = 0, overlap: int = 0) -> list[ChunkDraft]:
    """Split extracted text into overlapping, sentence-aware chunks.

    The splitter is deterministic and source-agnostic: fixed windows first,
    then the nearest paragraph/sentence boundary in the second half of the
    window. Locators are character offsets into the normalized text so the
    preview UI and the prompt can point back to the source.
    """
    max_chars = max_chars or settings.document_chunk_chars
    overlap = overlap or settings.document_chunk_overlap
    cleaned = (
        text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "").strip()
    )
    if not cleaned:
        return []

    chunks: list[ChunkDraft] = []
    start = 0
    length = len(cleaned)
    while start < length:
        end = min(start + max_chars, length)
        if end < length:
            window = cleaned[start:end]
            floor = max(1, max_chars // 2)
            cut = max(
                window.rfind("\n\n"),
                window.rfind(". "),
                window.rfind("! "),
                window.rfind("? "),
            )
            if cut >= floor:
                end = start + cut + 1
        raw = cleaned[start:end]
        piece = raw.strip()
        if piece:
            lead = len(raw) - len(raw.lstrip())
            trail = len(raw) - len(raw.rstrip())
            chunks.append(
                ChunkDraft(
                    text=piece,
                    locator=f"{CHUNK_LOCATOR_PREFIX} {start + lead}-{end - trail}",
                )
            )
        if end >= length:
            break
        next_start = max(start + 1, end - overlap)
        # Do not begin a chunk in the middle of a word when a nearby space exists.
        if (
            0 < next_start < length
            and cleaned[next_start - 1].isalnum()
            and cleaned[next_start].isalnum()
        ):
            space = cleaned.find(" ", next_start, min(length, next_start + 80))
            if space != -1:
                next_start = space + 1
        start = next_start
    return chunks


class DocumentService:
    def __init__(self, db: Session):
        self.db = db

    # ── extraction ──────────────────────────────────────────────────────────

    def extract(
        self, data: bytes, filename: str = "", content_type: str = ""
    ) -> ExtractedContent:
        name = (filename or "").lower()
        mime = (content_type or "").lower()
        if mime == "application/pdf" or name.endswith(".pdf"):
            return self._extract_pdf(data)
        if (
            name.endswith((".txt", ".md", ".markdown", ".text"))
            or mime.startswith("text/")
            or not name
        ):
            return ExtractedContent(text=self._decode(data))
        raise UnsupportedDocument(
            f"Unsupported file type for {filename or 'this upload'}; "
            "use .txt, .md or .pdf."
        )

    @staticmethod
    def _decode(data: bytes) -> str:
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                text = data.decode(encoding)
            except UnicodeDecodeError:
                continue
            if text.strip():
                return text
            raise DocumentError("The document is empty.")
        raise DocumentError("The file is not valid UTF-8 or Windows-1252 text.")

    @staticmethod
    def _extract_pdf(data: bytes) -> ExtractedContent:
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception as exc:  # pragma: no cover - depends on the PDF
                    raise DocumentError("Encrypted PDFs are not supported.") from exc
            pages = [(page.extract_text() or "") for page in reader.pages]
        except DocumentError:
            raise
        except Exception as exc:
            raise DocumentError(f"Could not read the PDF: {exc}") from exc

        text = "\n\n".join(page for page in pages if page.strip()).strip()
        if not text:
            raise DocumentError(
                "The PDF has no extractable text; scanned image PDFs need OCR first."
            )
        return ExtractedContent(text=text, page_texts=pages, page_count=len(pages))

    # ── preview / ingest ────────────────────────────────────────────────────

    def _drafts(
        self, content: ExtractedContent
    ) -> list[ChunkDraft]:
        if not content.page_texts:
            return chunk_text(content.text)
        drafts: list[ChunkDraft] = []
        for page_number, page_text in enumerate(content.page_texts, 1):
            for draft in chunk_text(page_text):
                drafts.append(
                    ChunkDraft(
                        text=draft.text,
                        locator=f"page {page_number} · {draft.locator}",
                    )
                )
        return drafts

    def _preview(
        self, title: str, content: ExtractedContent
    ) -> DocumentPreviewResponse:
        if not content.text.strip():
            raise DocumentError("The document is empty.")
        drafts = self._drafts(content)
        if not drafts:
            raise DocumentError("No readable text was found in the document.")
        if len(drafts) > settings.document_max_chunks:
            raise DocumentError(
                f"The document produced {len(drafts)} chunks, over the "
                f"{settings.document_max_chunks}-chunk limit. Split it into "
                "smaller documents."
            )
        return DocumentPreviewResponse(
            title=self._title(title, ""),
            content_chars=len(content.text),
            chunk_count=len(drafts),
            chunks=[
                DocumentPreviewChunk(
                    index=index,
                    locator=draft.locator,
                    text=draft.text,
                    tokens=(len(draft.text) + 3) // 4,
                )
                for index, draft in enumerate(drafts)
            ],
        )

    def preview_text(self, title: str, text: str) -> DocumentPreviewResponse:
        return self._preview(title, ExtractedContent(text=text))

    def preview_upload(
        self, data: bytes, filename: str = "", content_type: str = ""
    ) -> DocumentPreviewResponse:
        self._check_size(data)
        return self._preview("", self.extract(data, filename, content_type))

    def ingest_text(
        self,
        character_id: str,
        title: str,
        text: str,
        secret: bool = False,
    ) -> DocumentDetail:
        data = text.encode("utf-8")
        content = ExtractedContent(text=text)
        return self._ingest(
            character_id=character_id,
            title=title,
            content=content,
            kind="paste",
            name="Pasted text",
            mime_type="text/plain",
            byte_size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            secret=secret,
        )

    def ingest_upload(
        self,
        character_id: str,
        title: str,
        data: bytes,
        filename: str = "",
        content_type: str = "",
        secret: bool = False,
    ) -> DocumentDetail:
        self._check_size(data)
        content = self.extract(data, filename, content_type)
        return self._ingest(
            character_id=character_id,
            title=title,
            content=content,
            kind="upload",
            name=filename or "Upload",
            mime_type=content_type or "application/octet-stream",
            byte_size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            secret=secret,
        )

    def _ingest(
        self,
        *,
        character_id: str,
        title: str,
        content: ExtractedContent,
        kind: str,
        name: str,
        mime_type: str,
        byte_size: int,
        sha256: str,
        secret: bool = False,
    ) -> DocumentDetail:
        if not content.text.strip():
            raise DocumentError("The document is empty.")
        drafts = self._drafts(content)
        if not drafts:
            raise DocumentError("No readable text was found in the document.")
        if len(drafts) > settings.document_max_chunks:
            raise DocumentError(
                f"The document produced {len(drafts)} chunks, over the "
                f"{settings.document_max_chunks}-chunk limit. Split it into "
                "smaller documents."
            )

        document = Document(
            id=str(uuid.uuid4()),
            character_id=character_id,
            title=self._title(title, name),
            content=content.text,
            content_chars=len(content.text),
            chunk_count=len(drafts),
            status="ready",
            source_kind=kind,
            source_name=name,
            source_mime=mime_type,
            page_count=content.page_count,
            secret=secret,
            created_at=utcnow(),
        )
        source = DocumentSource(
            id=str(uuid.uuid4()),
            document_id=document.id,
            kind=kind,
            name=name,
            mime_type=mime_type,
            byte_size=byte_size,
            sha256=sha256,
            page_count=content.page_count,
            created_at=document.created_at,
        )
        vectors = self._embed([draft.text for draft in drafts])
        chunks = [
            DocumentChunk(
                id=str(uuid.uuid4()),
                document_id=document.id,
                character_id=character_id,
                chunk_index=index,
                locator=draft.locator,
                text=draft.text,
                embedding=json.dumps(vector) if vector is not None else None,
                created_at=document.created_at,
            )
            for index, (draft, vector) in enumerate(zip(drafts, vectors))
        ]
        self.db.add(document)
        self.db.add(source)
        self.db.add_all(chunks)
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        logger.info(
            "Ingested document %s for character %s (%d chunks, %d chars, source=%s)",
            document.id, character_id, len(chunks), len(content.text), kind,
        )
        return self.to_detail(document, chunks, [source])

    @staticmethod
    def _embed(texts: list[str]) -> list[Optional[list[float]]]:
        try:
            return list(embedding_service.embed_batch(texts))
        except Exception as exc:
            logger.warning(
                "Could not embed document chunks (%s); chunks will be ranked "
                "lexically until the embedding model is available.",
                exc,
            )
            return [None] * len(texts)

    @staticmethod
    def _title(title: str, fallback: str) -> str:
        value = (title or fallback or "Untitled document").strip()
        return value[:200] or "Untitled document"

    @staticmethod
    def _check_size(data: bytes) -> None:
        limit = max(1, settings.max_upload_mb) * 1024 * 1024
        if len(data) > limit:
            raise DocumentError(
                f"The file is larger than the {settings.max_upload_mb} MB limit."
            )
        if not data:
            raise DocumentError("The uploaded file is empty.")

    # ── reads / deletes ─────────────────────────────────────────────────────

    def list_for_character(self, character_id: str) -> list[DocumentSummary]:
        documents = (
            self.db.query(Document)
            .filter(Document.character_id == character_id)
            .order_by(Document.created_at.desc())
            .all()
        )
        return [self.to_summary(document) for document in documents]

    def get(self, document_id: str) -> Optional[Document]:
        return self.db.query(Document).filter(Document.id == document_id).first()

    def detail(self, document_id: str) -> Optional[DocumentDetail]:
        document = self.get(document_id)
        if document is None:
            return None
        chunks = (
            self.db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .all()
        )
        sources = (
            self.db.query(DocumentSource)
            .filter(DocumentSource.document_id == document_id)
            .order_by(DocumentSource.created_at)
            .all()
        )
        return self.to_detail(document, chunks, sources)

    def delete(self, document_id: str) -> bool:
        document = self.get(document_id)
        if document is None:
            return False
        self.db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).delete(synchronize_session=False)
        self.db.query(DocumentSource).filter(
            DocumentSource.document_id == document_id
        ).delete(synchronize_session=False)
        self.db.delete(document)
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return True

    def delete_for_character(self, character_id: str) -> int:
        """Bulk delete used by `CharacterService.delete`; returns document count."""
        documents = (
            self.db.query(Document.id)
            .filter(Document.character_id == character_id)
            .all()
        )
        ids = [row[0] for row in documents]
        if not ids:
            return 0
        self.db.query(DocumentChunk).filter(
            DocumentChunk.document_id.in_(ids)
        ).delete(synchronize_session=False)
        self.db.query(DocumentSource).filter(
            DocumentSource.document_id.in_(ids)
        ).delete(synchronize_session=False)
        self.db.query(Document).filter(Document.id.in_(ids)).delete(
            synchronize_session=False
        )
        return len(ids)

    def count(self, character_id: Optional[str] = None) -> int:
        query = self.db.query(Document)
        if character_id:
            query = query.filter(Document.character_id == character_id)
        return query.count()

    # ── retrieval ───────────────────────────────────────────────────────────

    def retrieve_for_prompt(
        self,
        character_id: str,
        query: str,
        *,
        top_k: int = 0,
        threshold: float = 0.0,
        embed_query: Optional[Callable[[], Optional[list[float]]]] = None,
    ) -> list[DocumentMatch]:
        """Return chunks relevant to this turn, with document provenance.

        Documents are supplementary context, not a replacement for memories, so
        this is a separate ranking with its own threshold. A turn with no query
        retrieves nothing: an opening scene should not be padded with arbitrary
        lorebook pages.
        """
        if not query.strip():
            return []
        top_k = top_k or settings.document_top_k
        threshold = threshold or settings.document_relevance_threshold
        rows = (
            self.db.query(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .filter(
                DocumentChunk.character_id == character_id,
                Document.status == "ready",
            )
            .all()
        )
        if not rows:
            return []

        query_vec = embed_query() if embed_query is not None else embedding_service.try_embed(query)
        terms = content_terms(query)
        names = proper_names(query)
        lexical = (
            lexical_scores(
                [chunk.text for chunk, _ in rows],
                terms,
                names,
                name_weight=settings.memory_name_weight,
            )
            if terms
            else [0.0] * len(rows)
        )

        scored: list[DocumentMatch] = []
        similarities = vector_scorer.score(
            ("lore", character_id), query_vec, tuple(chunk.embedding for chunk, _ in rows),
        )
        for (chunk, document), lexical_score, similarity in zip(rows, lexical, similarities):
            vector_score = similarity if similarity is not None else 0.0
            score = max(vector_score, lexical_score)
            if score < threshold:
                continue
            scored.append(
                DocumentMatch(
                    chunk=chunk,
                    document_title=document.title,
                    source_name=document.source_name,
                    score=score,
                    vector_score=vector_score,
                    lexical_score=lexical_score,
                    secret=bool(document.secret),
                )
            )

        scored.sort(key=lambda match: match.score, reverse=True)
        kept: list[DocumentMatch] = []
        per_document: dict[str, int] = {}
        for match in scored:
            used = per_document.get(match.chunk.document_id, 0)
            if used >= MAX_CHUNKS_PER_DOCUMENT:
                continue
            per_document[match.chunk.document_id] = used + 1
            kept.append(match)
            if len(kept) >= max(0, top_k):
                break
        return kept

    # ── serialization ───────────────────────────────────────────────────────

    def to_summary(self, document: Document) -> DocumentSummary:
        return DocumentSummary(
            id=document.id,
            character_id=document.character_id,
            title=document.title,
            status=document.status,
            source_kind=document.source_kind,
            source_name=document.source_name,
            source_mime=document.source_mime,
            page_count=document.page_count,
            chunk_count=document.chunk_count,
            content_chars=document.content_chars,
            secret=bool(document.secret),
            created_at=iso_utc(document.created_at) or "",
        )

    def to_detail(
        self,
        document: Document,
        chunks: list[DocumentChunk],
        sources: list[DocumentSource],
    ) -> DocumentDetail:
        return DocumentDetail(
            **self.to_summary(document).model_dump(),
            chunks=[
                DocumentChunkResponse(
                    id=chunk.id,
                    chunk_index=chunk.chunk_index,
                    locator=chunk.locator,
                    text=chunk.text,
                    created_at=iso_utc(chunk.created_at) or "",
                )
                for chunk in chunks
            ],
            sources=[
                DocumentSourceResponse(
                    id=source.id,
                    kind=source.kind,
                    name=source.name,
                    mime_type=source.mime_type,
                    byte_size=source.byte_size,
                    sha256=source.sha256,
                    page_count=source.page_count,
                    created_at=iso_utc(source.created_at) or "",
                )
                for source in sources
            ],
        )
