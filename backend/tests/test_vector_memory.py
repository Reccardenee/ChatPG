import pytest
from app.services.vector_memory import vector_memory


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


def test_get_memories_by_type(db_session):
    char_id = "char-2"
    vector_memory.add_memory(char_id, "Event 1", memory_type="episodic", importance=0.5, db=db_session)
    vector_memory.add_memory(char_id, "Fact about king", memory_type="semantic", importance=0.8, db=db_session)

    episodic = vector_memory.get_memories(char_id, memory_type="episodic", db=db_session)
    assert len(episodic) == 1
    assert episodic[0].summary == "Event 1"


def test_get_relevant(db_session):
    char_id = "char-3"
    vector_memory.add_memory(char_id, "Player fought the dragon", importance=0.9, db=db_session)
    vector_memory.add_memory(char_id, "Player bought a potion", importance=0.3, db=db_session)

    relevant = vector_memory.get_relevant(char_id, query="dragon", limit=5, db=db_session)
    assert len(relevant) >= 1
    assert relevant[0].summary is not None


def test_relevance_uses_importance(db_session):
    char_id = "char-4"
    vector_memory.add_memory(char_id, "Minor event", importance=0.1, db=db_session)
    vector_memory.add_memory(char_id, "Major event", importance=0.95, db=db_session)

    relevant = vector_memory.get_relevant(char_id, limit=5, db=db_session)
    assert relevant[0].summary == "Major event"
