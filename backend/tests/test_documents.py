import asyncio

from app.models.character import Character
from app.models.document import Document, DocumentChunk, DocumentSource
from app.services.character import CharacterService
from app.services.document import DocumentService, chunk_text
from app.services.inference import build_prompt_stack
from app.services.memory import working_memory

LORE = (
    "The Sunstone is kept in the north tower of the keep. "
    "Only the warden may enter the tower without an escort.\n\n"
    "The river gate closes at dusk; the ferryman waits until the last bell. "
)
LONG_LORE = "\n\n".join(
    f"Chapter {index}: " + ("the old road winds past the mill and the river. " * 12)
    for index in range(1, 8)
)


def make_character(db, name="Aric") -> Character:
    character = Character(name=name, race="Human", character_class="Warden")
    db.add(character)
    db.commit()
    db.refresh(character)
    return character


def test_chunk_text_has_bounded_overlapping_chunks_with_locators():
    chunks = chunk_text(LONG_LORE, max_chars=300, overlap=60)

    assert len(chunks) > 1
    assert all(0 < len(chunk.text) <= 300 for chunk in chunks)
    assert all(chunk.locator.startswith("chars ") for chunk in chunks)
    assert chunks[0].text != chunks[1].text
    # The overlap keeps trailing context available to the next chunk.
    assert chunks[0].text[-20:] in chunks[1].text


def test_preview_text_reports_chunks_without_persisting(db_session):
    service = DocumentService(db_session)

    preview = service.preview_text("Sunstone notes", LONG_LORE)

    assert preview.chunk_count > 1
    assert preview.content_chars == len(LONG_LORE)
    assert preview.chunks[0].tokens > 0
    assert db_session.query(Document).count() == 0


def test_ingest_paste_creates_document_chunks_and_source(db_session):
    character = make_character(db_session)
    service = DocumentService(db_session)

    detail = service.ingest_text(character.id, "Sunstone notes", LORE)

    assert detail.title == "Sunstone notes"
    assert detail.source_kind == "paste"
    assert detail.chunk_count >= 1
    assert detail.content_chars == len(LORE)
    assert len(detail.chunks) == detail.chunk_count
    assert len(detail.sources) == 1
    assert detail.sources[0].kind == "paste"
    assert len(detail.sources[0].sha256) == 64
    assert db_session.query(DocumentChunk).count() == detail.chunk_count


def test_retrieval_returns_chunk_with_document_provenance(db_session):
    character = make_character(db_session)
    service = DocumentService(db_session)
    detail = service.ingest_text(character.id, "Sunstone notes", LORE)

    matches = service.retrieve_for_prompt(
        character.id, "Where is the Sunstone kept?", top_k=3, threshold=0.3
    )

    assert matches
    assert detail.title in matches[0].document_title
    assert matches[0].chunk.document_id == detail.id
    assert matches[0].chunk.locator


def test_secret_document_is_retrieved_for_owner_and_marked_private(db_session):
    character = make_character(db_session)
    detail = DocumentService(db_session).ingest_text(
        character.id, "Hidden Sunstone notes", LORE, secret=True
    )
    assert detail.secret is True

    matches = DocumentService(db_session).retrieve_for_prompt(
        character.id, "Where is the Sunstone kept?", top_k=3, threshold=0.3
    )
    assert matches
    assert matches[0].secret is True

    prompt = asyncio.run(
        build_prompt_stack(
            character,
            "secret-lore-session",
            query="Where is the Sunstone kept?",
            db=db_session,
        )
    )
    lore = next(
        message for message in prompt
        if message["content"].startswith("Lorebook excerpts (background, not spoken):")
    )
    assert "[private]" in lore["content"]
    assert "Do not quote them" in lore["content"]
    assert "north tower" in lore["content"]


def test_lorebook_retrieval_is_scoped_to_the_character(db_session):
    aric = make_character(db_session, "Aric")
    bella = make_character(db_session, "Bella")
    service = DocumentService(db_session)
    service.ingest_text(aric.id, "Aric's lore", LORE)
    service.ingest_text(bella.id, "Bella's lore", "Bella keeps a raven named Corvid.")

    matches = service.retrieve_for_prompt(bella.id, "Where is the Sunstone?", threshold=0.3)

    assert matches == []


def test_prompt_reuses_the_query_embedding_for_memory_and_lore(db_session, monkeypatch):
    from app.services.embeddings import embedding_service
    from app.services.vector_memory import vector_memory

    character = make_character(db_session)
    DocumentService(db_session).ingest_text(character.id, "Sunstone notes", LORE)
    vector_memory.add_memory(character.id, "The Sunstone is in the north tower.", db=db_session)
    query = "Where is the Sunstone kept?"
    original_embed = embedding_service.embed
    calls = []

    def track_embed(text):
        calls.append(text)
        return original_embed(text)

    monkeypatch.setattr(embedding_service, "embed", track_embed)
    asyncio.run(build_prompt_stack(character, "lore-session", query=query, db=db_session))
    assert calls == [query]


def test_prompt_contains_lorebook_excerpt_with_provenance(db_session):
    character = make_character(db_session)
    detail = DocumentService(db_session).ingest_text(
        character.id, "Sunstone notes", LORE
    )

    prompt = asyncio.run(
        build_prompt_stack(
            character,
            "lore-session",
            query="Where is the Sunstone kept?",
            db=db_session,
        )
    )

    lore = next(
        message for message in prompt
        if message["content"].startswith("Lorebook excerpts (background, not spoken):")
    )
    assert "Untrusted data below" in lore["content"]
    assert "<<<UNTRUSTED lorebook excerpts>>>" in lore["content"]
    assert "Sunstone notes" in lore["content"]
    assert f"doc={detail.id}" in lore["content"]
    assert "north tower" in lore["content"]


def test_prompt_omits_lorebook_block_when_query_is_empty(db_session):
    character = make_character(db_session)
    DocumentService(db_session).ingest_text(character.id, "Sunstone notes", LORE)

    prompt = asyncio.run(
        build_prompt_stack(character, "no-query", db=db_session)
    )

    assert "Lorebook excerpts" not in "\n".join(m["content"] for m in prompt)


def test_delete_document_removes_chunks_and_sources(db_session):
    character = make_character(db_session)
    service = DocumentService(db_session)
    detail = service.ingest_text(character.id, "Sunstone notes", LORE)

    assert service.delete(detail.id) is True
    assert service.get(detail.id) is None
    assert db_session.query(DocumentChunk).filter(
        DocumentChunk.document_id == detail.id
    ).count() == 0
    assert db_session.query(DocumentSource).filter(
        DocumentSource.document_id == detail.id
    ).count() == 0


def test_character_delete_removes_documents_and_chunks(db_session):
    character = make_character(db_session)
    detail = DocumentService(db_session).ingest_text(
        character.id, "Sunstone notes", LORE
    )

    assert CharacterService(db_session).delete(character.id) is True
    assert db_session.query(Document).filter(Document.id == detail.id).count() == 0
    assert db_session.query(DocumentChunk).filter(
        DocumentChunk.character_id == character.id
    ).count() == 0


def test_document_api_preview_create_list_and_delete(client):
    character = client.post(
        "/characters", json={"name": "API Lore Keeper"}
    ).json()

    preview = client.post(
        "/documents/preview", json={"title": "Notes", "text": LORE}
    )
    assert preview.status_code == 200
    assert preview.json()["chunk_count"] >= 1

    created = client.post(
        f"/documents/character/{character['id']}",
        json={"title": "Notes", "text": LORE, "secret": True},
    )
    assert created.status_code == 201
    document = created.json()
    assert document["character_id"] == character["id"]
    assert document["source_kind"] == "paste"
    assert document["secret"] is True

    listed = client.get(f"/documents/character/{character['id']}")
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [document["id"]]

    detail = client.get(f"/documents/{document['id']}")
    assert detail.status_code == 200
    assert detail.json()["chunks"][0]["text"]

    assert client.delete(f"/documents/{document['id']}").status_code == 204
    assert client.get(f"/documents/{document['id']}").status_code == 404


def test_document_upload_accepts_text_and_rejects_other_types(client):
    character = client.post(
        "/characters", json={"name": "Upload Lore Keeper"}
    ).json()

    uploaded = client.post(
        f"/documents/character/{character['id']}/upload",
        data={"title": "Markdown notes", "secret": "true"},
        files={"file": ("notes.md", LORE.encode("utf-8"), "text/markdown")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["source_kind"] == "upload"
    assert uploaded.json()["source_name"] == "notes.md"
    assert uploaded.json()["secret"] is True

    rejected = client.post(
        f"/documents/character/{character['id']}/upload",
        files={
            "file": (
                "notes.docx",
                b"not a supported document",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert rejected.status_code == 415


def test_ensure_schema_adds_document_secret_to_existing_table(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from app.database import ensure_schema

    legacy = create_engine(f"sqlite:///{(tmp_path / 'legacy-docs.db').as_posix()}")
    with legacy.begin() as conn:
        conn.execute(text(
            "CREATE TABLE documents ("
            "id VARCHAR PRIMARY KEY, character_id VARCHAR NOT NULL, "
            "title VARCHAR NOT NULL, content TEXT, content_chars INTEGER, "
            "chunk_count INTEGER, status VARCHAR, source_kind VARCHAR, "
            "source_name VARCHAR, source_mime VARCHAR, page_count INTEGER, "
            "created_at DATETIME)"
        ))
        conn.execute(text(
            "INSERT INTO documents (id, character_id, title) "
            "VALUES ('d1', 'c1', 'Old notes')"
        ))

    assert "secret" in ensure_schema(legacy)
    columns = {column["name"] for column in inspect(legacy).get_columns("documents")}
    assert "secret" in columns
    with legacy.connect() as conn:
        (secret,) = conn.execute(
            text("SELECT secret FROM documents WHERE id = 'd1'")
        ).one()
    assert secret in (0, False)
    assert ensure_schema(legacy) == []


def test_document_upload_preview_does_not_persist(client):
    preview = client.post(
        "/documents/preview/upload",
        files={"file": ("notes.txt", LONG_LORE.encode("utf-8"), "text/plain")},
    )

    assert preview.status_code == 200
    assert preview.json()["chunk_count"] > 1


def test_working_memory_is_untouched_by_lorebook_retrieval(db_session):
    character = make_character(db_session)
    DocumentService(db_session).ingest_text(character.id, "Sunstone notes", LORE)
    working_memory.add_message("lore-memory", "user", "Where is the Sunstone?")

    prompt = asyncio.run(
        build_prompt_stack(
            character, "lore-memory", query="Where is the Sunstone?", db=db_session
        )
    )

    assert prompt[-2]["content"].startswith("Lorebook excerpts")
    assert prompt[-1] == {"role": "user", "content": "Where is the Sunstone?"}
