from app.services.memory import WorkingMemory, working_memory


def test_working_memory_add_and_retrieve():
    session_id = "test-session-1"
    working_memory.add_message(session_id, "user", "Hello")
    working_memory.add_message(session_id, "assistant", "Hi there", character_id="npc-1")
    history = working_memory.get_history(session_id)
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["content"] == "Hi there"
    assert history[1]["character_id"] == "npc-1"


def test_working_memory_max_size():
    session_id = "test-session-2"
    for i in range(25):
        working_memory.add_message(session_id, "user", f"msg {i}")
    history = working_memory.get_history(session_id)
    assert len(history) == 20
    assert history[0]["content"] == "msg 5"


def test_pinned_messages_survive_capacity_pressure():
    wm = WorkingMemory(max_messages=3, max_sessions=2)
    wm.add_message("pinned", "user", "Pinned premise", pinned=True)
    for index in range(4):
        wm.add_message("pinned", "user", f"msg {index}")

    history = wm.get_history("pinned")
    assert len(history) == 3
    assert history[0]["content"] == "Pinned premise"
    assert [message["content"] for message in history] == [
        "Pinned premise", "msg 2", "msg 3",
    ]


def test_new_message_survives_when_all_old_messages_are_pinned():
    wm = WorkingMemory(max_messages=2, max_sessions=1)
    wm.add_message("all-pinned", "user", "Premise one", pinned=True)
    wm.add_message("all-pinned", "user", "Premise two", pinned=True)
    wm.add_message("all-pinned", "user", "Current question")

    assert [message["content"] for message in wm.get_history("all-pinned")] == [
        "Premise two", "Current question",
    ]


def test_working_memory_empty_session():
    assert working_memory.get_history("nonexistent") == []


def test_add_message_uses_default_params():
    """The optional params have no side effects when omitted."""
    session_id = "test-session-3"
    working_memory.add_message(session_id, "user", "Hello")
    history = working_memory.get_history(session_id)
    assert len(history) == 1


def test_sessions_are_evicted_lru():
    wm = WorkingMemory(max_messages=5, max_sessions=2)
    wm.add_message("a", "user", "1")
    wm.add_message("b", "user", "2")
    wm.get_history("a")
    wm.create_session("a")  # touch "a"
    wm.add_message("c", "user", "3")
    assert wm.get_history("b") == []
    assert wm.get_history("a") and wm.get_history("c")


def test_pop_last_assistant_persists(db_session):
    from app.services.message import MessageService

    session_id = "test-session-4"
    working_memory.add_message(session_id, "user", "Hi", db=db_session)
    working_memory.add_message(session_id, "assistant", "Hello", db=db_session)

    removed = working_memory.pop_last_assistant(session_id, db=db_session)
    assert removed["content"] == "Hello"
    assert [m["role"] for m in working_memory.get_history(session_id)] == ["user"]
    assert [m.role for m in MessageService(db_session).get_session_messages(session_id)] == ["user"]
    # Nothing to pop when the last turn is not an assistant reply.
    assert working_memory.pop_last_assistant(session_id, db=db_session) is None


def test_load_from_db_keeps_speaker(db_session):
    session_id = "test-session-5"
    working_memory.add_message(session_id, "assistant", "Hello", character_id="npc-9", db=db_session)
    working_memory.clear(session_id)
    working_memory.load_from_db(session_id, db_session)
    assert working_memory.get_history(session_id)[0]["character_id"] == "npc-9"


def test_load_from_db_keeps_only_recent_prompt_history(db_session):
    wm = WorkingMemory(max_messages=3)
    for index in range(6):
        wm.add_message("long-session", "user", f"Line {index}", db=db_session)
    wm.clear("long-session")
    wm.load_from_db("long-session", db_session)
    assert [message["content"] for message in wm.get_history("long-session")] == [
        "Line 3", "Line 4", "Line 5",
    ]
