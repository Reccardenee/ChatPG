import pytest

from app.models.memory import Memory
from app.services.embeddings import embedding_service
from app.services.vector_memory import (
    POLICY_AMBIGUOUS,
    POLICY_BAD,
    POLICY_DEGRADED,
    POLICY_GOOD,
    assess_retrieval,
    vector_memory,
)


def test_assess_retrieval_classifies_good_ambiguous_bad_and_degraded():
    good = assess_retrieval([(object(), 0.70), (object(), 0.40)], 0.44, 0.12)
    assert good.policy == POLICY_GOOD
    assert good.top1 == pytest.approx(0.70)
    assert good.margin == pytest.approx(0.30)
    assert good.count == 1

    ambiguous = assess_retrieval([(object(), 0.60), (object(), 0.55)], 0.44, 0.12)
    assert ambiguous.policy == POLICY_AMBIGUOUS
    assert ambiguous.count == 2

    bad = assess_retrieval([(object(), 0.43), (object(), 0.42)], 0.44, 0.12)
    assert bad.policy == POLICY_BAD
    assert bad.count == 0

    degraded = assess_retrieval([(object(), 0.30)], 0.44, 0.12, semantic=False)
    assert degraded.policy == POLICY_DEGRADED

    empty = assess_retrieval([], 0.44, 0.12)
    assert empty.policy == POLICY_BAD
    assert empty.count == 0


def test_assess_retrieval_treats_weak_but_distinct_leader_as_ambiguous():
    weak = assess_retrieval([(object(), 0.40), (object(), 0.20)], 0.44, 0.12)
    assert weak.policy == POLICY_AMBIGUOUS
    assert weak.count == 0
    assert weak.margin == pytest.approx(0.20)

    # A lone low-score candidate has no separation evidence.
    lone_weak = assess_retrieval([(object(), 0.40)], 0.44, 0.12)
    assert lone_weak.policy == POLICY_BAD


def test_assess_retrieval_lone_memory_uses_top1_as_margin():
    lone = assess_retrieval([(object(), 0.70)], 0.44, 0.12)
    assert lone.margin == pytest.approx(0.70)
    assert lone.policy == POLICY_GOOD


def test_add_and_retrieve_memory(db_session):
    char_id = "char-1"
    entry = vector_memory.add_memory(
        character_id=char_id,
        summary="Player saved the village",
        memory_type="episodic",
        importance=0.9,
        db=db_session,
    )
    assert entry.id is not None
    assert entry.character_id == char_id
    assert entry.importance == 0.9


def test_secret_memory_round_trips_and_update_clears_it(db_session):
    entry = vector_memory.add_memory(
        "char-secret",
        "The duke poisoned the well",
        db=db_session,
        secret=True,
    )

    assert entry.secret is True
    assert vector_memory.get_memory_by_id(entry.id, db_session).secret is True

    updated = vector_memory.update_memory(entry.id, db_session, secret=False)
    assert updated.secret is False
    assert vector_memory.get_memory_by_id(entry.id, db_session).secret is False


def test_replacing_a_memory_preserves_its_secrecy(db_session):
    old = vector_memory.add_memory(
        "char-secret",
        "The duke poisoned the well",
        db=db_session,
        secret=True,
    )

    replaced = vector_memory.replace_memory(
        old.id,
        character_id="char-secret",
        summary="The duke poisoned the well and blamed the miller",
        db=db_session,
    )

    assert replaced is not None
    assert replaced.secret is True


def test_add_memory_normalizes_values(db_session):
    entry = vector_memory.add_memory("char-x", "Odd", memory_type="dream", importance=7, db=db_session)
    assert entry.memory_type == "episodic"
    assert entry.importance == 1.0


def test_get_memories_by_type(db_session):
    char_id = "char-2"
    vector_memory.add_memory(char_id, "Event 1", memory_type="episodic", importance=0.5, db=db_session)
    vector_memory.add_memory(char_id, "Fact about king", memory_type="semantic", importance=0.8, db=db_session)

    episodic = vector_memory.get_memories(char_id, memory_type="episodic", db=db_session)
    assert len(episodic) == 1
    assert episodic[0].summary == "Event 1"


def test_get_memories_pagination(db_session):
    char_id = "char-p"
    for i in range(5):
        vector_memory.add_memory(char_id, f"Event {i}", importance=i / 10, db=db_session)
    first = vector_memory.get_memories(char_id, limit=2, db=db_session)
    second = vector_memory.get_memories(char_id, limit=2, offset=2, db=db_session)
    assert [m.summary for m in first] == ["Event 4", "Event 3"]
    assert [m.summary for m in second] == ["Event 2", "Event 1"]


def test_get_relevant_ranks_matching_memory_first(db_session):
    char_id = "char-3"
    vector_memory.add_memory(char_id, "Player bought a potion", importance=0.5, db=db_session)
    vector_memory.add_memory(char_id, "Player fought the dragon", importance=0.5, db=db_session)

    relevant = vector_memory.get_relevant(char_id, query="the dragon", limit=5, db=db_session)
    assert relevant[0].summary == "Player fought the dragon"


def test_relevance_uses_importance(db_session):
    char_id = "char-4"
    vector_memory.add_memory(char_id, "Minor event", importance=0.1, db=db_session)
    vector_memory.add_memory(char_id, "Major event", importance=0.95, db=db_session)

    relevant = vector_memory.get_relevant(char_id, limit=5, db=db_session)
    assert relevant[0].summary == "Major event"


def test_find_duplicate(db_session):
    char_id = "char-5"
    vector_memory.add_memory(char_id, "The blacksmith owes the player money", db=db_session)
    same = embedding_service.embed("The blacksmith owes the player money")
    other = embedding_service.embed("A storm destroyed the harbor")
    assert vector_memory.find_duplicate(char_id, same, 0.9, db_session) is not None
    assert vector_memory.find_duplicate(char_id, other, 0.9, db_session) is None
    assert vector_memory.find_duplicate("someone-else", same, 0.9, db_session) is None


def test_memory_works_without_embedding_model(db_session, monkeypatch):
    def unavailable(_text):
        raise ImportError("sentence_transformers is not installed")

    monkeypatch.setattr(embedding_service, "embed", unavailable)
    char_id = "char-6"
    vector_memory.add_memory(char_id, "Minor event", importance=0.2, db=db_session)
    vector_memory.add_memory(char_id, "Major event", importance=0.9, db=db_session)

    relevant = vector_memory.get_relevant(char_id, query="anything", db=db_session)
    assert [m.summary for m in relevant] == ["Major event", "Minor event"]
    assert vector_memory.find_duplicate(char_id, embedding_service.try_embed("Major event"), 0.9, db_session) is None


def test_ensure_schema_adds_memory_columns_and_backfills_valid_from(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from app.database import ensure_schema

    legacy = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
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
            "summary, created_at) VALUES ('m1', 'c1', 'semantic', 0.5, "
            "'old fact', '2026-01-01 00:00:00')"
        ))

    assert set(ensure_schema(legacy)) == {
        "valid_from", "valid_to", "superseded_by", "source_message_id",
        "source", "trust", "source_document_id", "secret",
    }
    columns = {column["name"] for column in inspect(legacy).get_columns("memories")}
    assert {
        "valid_from", "valid_to", "superseded_by", "source_message_id",
        "source", "trust", "secret",
    } <= columns
    with legacy.connect() as conn:
        valid_from, source, trust, secret = conn.execute(
            text(
                "SELECT valid_from, source, trust, secret FROM memories "
                "WHERE id = 'm1'"
            )
        ).one()
    assert valid_from is not None
    assert source == "unknown"
    assert trust == "untrusted"
    assert secret in (0, False)
    # Idempotent: a second startup adds nothing.
    assert ensure_schema(legacy) == []


def test_memory_provenance_defaults_and_overrides(db_session):
    default = vector_memory.add_memory(
        "char-provenance", "An extracted fact", db=db_session
    )
    manual = vector_memory.add_memory(
        "char-provenance", "A manual fact", db=db_session, source="manual"
    )

    assert default.source == "extraction"
    assert default.trust == "untrusted"
    assert manual.source == "manual"
    assert manual.trust == "untrusted"

    row = db_session.get(Memory, manual.id)
    assert (row.source, row.trust) == ("manual", "untrusted")
    assert vector_memory.get_memory_by_id(manual.id, db_session).source == "manual"
