from app.services.memory import working_memory


def test_pop_last_n_removes_correct_number():
    session_id = "pop-test-1"
    working_memory.clear(session_id)
    for i in range(5):
        working_memory.add_message(session_id, "user", f"msg {i}")
    working_memory.pop_last_n(session_id, 2)
    history = working_memory.get_history(session_id)
    assert len(history) == 3
    assert history[-1]["content"] == "msg 2"


def test_pop_last_n_more_than_available():
    session_id = "pop-test-2"
    working_memory.clear(session_id)
    working_memory.add_message(session_id, "user", "only one")
    working_memory.pop_last_n(session_id, 10)
    assert working_memory.get_history(session_id) == []


def test_pop_last_n_nonexistent_session():
    working_memory.pop_last_n("nonexistent", 2)


def test_pop_last_n_zero():
    session_id = "pop-test-3"
    working_memory.clear(session_id)
    working_memory.add_message(session_id, "user", "msg")
    working_memory.pop_last_n(session_id, 0)
    assert len(working_memory.get_history(session_id)) == 1
