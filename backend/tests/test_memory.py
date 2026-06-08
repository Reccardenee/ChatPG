from app.services.memory import working_memory


def test_working_memory_add_and_retrieve():
    session_id = "test-session-1"
    working_memory.clear(session_id)
    working_memory.add_message(session_id, "user", "Hello")
    working_memory.add_message(session_id, "assistant", "Hi there")
    history = working_memory.get_history(session_id)
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["content"] == "Hi there"


def test_working_memory_max_size():
    session_id = "test-session-2"
    working_memory.clear(session_id)
    for i in range(25):
        working_memory.add_message(session_id, "user", f"msg {i}")
    history = working_memory.get_history(session_id)
    assert len(history) == 20
    assert history[0]["content"] == "msg 5"


def test_working_memory_empty_session():
    assert working_memory.get_history("nonexistent") == []


def test_add_message_uses_default_params():
    """Verify the new optional params have no side effects when omitted."""
    session_id = "test-session-3"
    working_memory.clear(session_id)
    working_memory.add_message(session_id, "user", "Hello")
    history = working_memory.get_history(session_id)
    assert len(history) == 1
