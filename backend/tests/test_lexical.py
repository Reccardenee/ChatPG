from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, text

from app.config import settings
from app.database import ensure_schema
from app.models.memory import Memory
from app.services import lexical
from app.services import vector_memory as vector_memory_module
from app.services.embeddings import embedding_service
from app.services.vector_memory import POLICY_GOOD, vector_memory


def test_content_terms_drop_stopwords_but_keep_negations():
    assert lexical.content_terms(
        "What did you promise about the old gate?"
    ) == ["promise", "old", "gate"]
    terms = lexical.content_terms("Do you not trust the Order?")
    assert "not" in terms
    assert "trust" in terms
    assert "order" in terms


def test_prefix_matching_handles_inflections_and_compounds():
    promised = lexical.lexical_scores(["She promised to return"], ["promise"])
    childhood = lexical.lexical_scores(["Her childhood was hard"], ["child"])
    assert promised[0] > 0.0
    assert childhood[0] > 0.0
    assert lexical.lexical_scores(["An unrelated fact"], ["promise"])[0] == 0.0


def test_lexical_scores_reward_full_query_coverage():
    texts = [
        "Mirelle owes the merchant Voss 200 silver.",
        "The merchant guild keeps a ledger.",
    ]
    scores = lexical.lexical_scores(
        texts, ["mirelle", "voss"], frozenset({"mirelle", "voss"})
    )
    assert scores[0] == pytest.approx(1.0)
    assert scores[1] == 0.0


def test_fts_index_tracks_insert_update_and_delete(db_session):
    entry = vector_memory.add_memory(
        "char-fts", "Mirelle owes Voss 200 silver", db=db_session,
    )
    hits, ready = lexical.search_lexical(db_session, "char-fts", "silver")
    assert ready is True
    assert [hit.memory_id for hit in hits] == [entry.id]

    db_session.query(Memory).filter(Memory.id == entry.id).update(
        {"summary": "Mirelle repaid Voss"}
    )
    db_session.commit()
    hits, _ = lexical.search_lexical(db_session, "char-fts", "silver")
    assert hits == []
    hits, _ = lexical.search_lexical(db_session, "char-fts", "repaid")
    assert [hit.memory_id for hit in hits] == [entry.id]

    db_session.delete(db_session.get(Memory, entry.id))
    db_session.commit()
    hits, _ = lexical.search_lexical(db_session, "char-fts", "repaid")
    assert hits == []


def test_ensure_schema_rebuilds_fts_for_legacy_rows(tmp_path):
    legacy = create_engine(f"sqlite:///{(tmp_path / 'legacy-fts.db').as_posix()}")
    with legacy.begin() as conn:
        conn.execute(text(
            "CREATE TABLE memories ("
            "id VARCHAR PRIMARY KEY, character_id VARCHAR NOT NULL, "
            "memory_type VARCHAR NOT NULL, importance FLOAT NOT NULL, "
            "summary TEXT NOT NULL, content TEXT, embedding TEXT, "
            "session_id VARCHAR, scene_id VARCHAR, created_at DATETIME)"
        ))
        conn.execute(text(
            "INSERT INTO memories (id, character_id, memory_type, importance, "
            "summary, created_at) VALUES ('legacy-1', 'char-legacy', 'semantic', "
            "0.5, 'Legacy fact about the north gate', '2026-01-01 00:00:00')"
        ))

    ensure_schema(legacy)

    with legacy.connect() as conn:
        rows = conn.execute(text(
            "SELECT m.id FROM memories_fts "
            "JOIN memories m ON m.rowid = memories_fts.rowid "
            "WHERE memories_fts MATCH 'legacy'"
        )).all()
    assert [row[0] for row in rows] == ["legacy-1"]


def test_hybrid_ranks_exact_name_first_without_embeddings(db_session, monkeypatch):
    monkeypatch.setattr(embedding_service, "try_embed", lambda _text: None)
    vector_memory.add_memory(
        "char-hybrid", "The harbor master counts every crate.", importance=0.95,
        db=db_session,
    )
    exact = vector_memory.add_memory(
        "char-hybrid", "Mirelle owes Voss 200 silver.", importance=0.1,
        db=db_session,
    )

    detailed = vector_memory.get_relevant_detailed(
        "char-hybrid", query="Mirelle and Voss", limit=5, db=db_session,
    )
    assert detailed[0].entry.id == exact.id
    assert detailed[0].lexical_rank == 1
    assert detailed[0].lexical_score == pytest.approx(1.0)

    kept, assessment = vector_memory.retrieve_for_prompt(
        "char-hybrid",
        query="Mirelle and Voss",
        top_k=5,
        threshold=settings.memory_relevance_threshold,
        good_margin=settings.memory_good_margin,
        db=db_session,
    )
    assert [entry.id for entry, _ in kept] == [exact.id]
    assert assessment.policy == POLICY_GOOD
    assert assessment.semantic is True


def test_hybrid_lexical_search_respects_as_of(db_session, monkeypatch):
    monkeypatch.setattr(embedding_service, "try_embed", lambda _text: None)
    old = vector_memory.add_memory(
        "char-as-of", "Mirelle owes Voss 200 silver", importance=0.5,
        db=db_session,
    )
    before = datetime.now(timezone.utc)
    new = vector_memory.replace_memory(
        old.id,
        character_id="char-as-of",
        summary="Mirelle repaid Voss",
        importance=0.5,
        db=db_session,
    )
    assert new is not None

    current = vector_memory.get_relevant_detailed(
        "char-as-of", query="silver", db=db_session,
    )
    assert all(match.entry.id != old.id for match in current)

    historical = vector_memory.get_relevant_detailed(
        "char-as-of", query="silver", db=db_session, as_of=before,
    )
    assert [match.entry.id for match in historical] == [old.id]
    assert historical[0].lexical_rank == 1


def test_hybrid_falls_back_when_fts5_is_unavailable(db_session, monkeypatch):
    monkeypatch.setattr(embedding_service, "try_embed", lambda _text: None)
    exact = vector_memory.add_memory(
        "char-no-fts", "Mirelle owes Voss 200 silver", importance=0.2,
        db=db_session,
    )
    vector_memory.add_memory(
        "char-no-fts", "The harbor master counts every crate.", importance=0.9,
        db=db_session,
    )
    monkeypatch.setattr(
        vector_memory_module, "search_lexical", lambda *args, **kwargs: ([], False)
    )

    detailed = vector_memory.get_relevant_detailed(
        "char-no-fts", query="Mirelle and Voss", db=db_session,
    )
    assert detailed[0].entry.id == exact.id
    assert detailed[0].lexical_rank == 1


def test_hybrid_disabled_restores_vector_only_ranking(db_session, monkeypatch):
    monkeypatch.setattr(settings, "memory_hybrid_enabled", False)
    vector_memory.add_memory(
        "char-vector", "Mirelle and Voss argued about the harbor master.",
        importance=0.95, db=db_session,
    )
    vector_memory.add_memory(
        "char-vector", "Mirelle owes Voss 200 silver.", importance=0.2,
        db=db_session,
    )

    detailed = vector_memory.get_relevant_detailed(
        "char-vector", query="Mirelle and Voss", db=db_session,
    )
    assert detailed[0].entry.summary.startswith("Mirelle and Voss argued")
    assert all(match.lexical_score == 0.0 for match in detailed)
    assert all(match.rrf == 0.0 for match in detailed)
    assert all(match.lexical_rank is None for match in detailed)


def test_search_lexical_reports_missing_fts_table(db_session):
    db_session.execute(text("DROP TABLE memories_fts"))
    db_session.commit()

    hits, ready = lexical.search_lexical(db_session, "char-fts", "voss")
    assert hits == []
    assert ready is False
