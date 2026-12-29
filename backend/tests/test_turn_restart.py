import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4


_RUN_CHAT = """
import json
import os
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.providers.base import Provider


class RestartProvider(Provider):
    async def stream(self, messages, **kwargs):
        os._exit(73)
        yield  # This is an async generator, even when the process exits.

    async def generate(self, messages, **kwargs):
        if os.environ["CHAT_RESTART_MODE"] == "replay":
            raise AssertionError("A completed turn must not call the model")
        return "We reached the inn."

    async def health(self):
        return True


mode = os.environ["CHAT_RESTART_MODE"]
with TestClient(app) as client, patch("app.routers.api.get_provider", return_value=RestartProvider()), \\
        patch("app.routers.api.run_memory_extraction", new_callable=AsyncMock):
    request = json.loads(os.environ["CHAT_RESTART_REQUEST"])
    if mode == "interrupt":
        created = client.post("/characters", json={"name": "Aric",
                              "guardrails_config": {"enabled": False}})
        created.raise_for_status()
        request["character_id"] = created.json()["id"]
        response = client.post("/chat/stream", json=request)
    else:
        response = client.post("/chat", json=request)
    response.raise_for_status()
    print(response.text)
"""


def test_restart_and_retry_commits_exactly_one_exchange(tmp_path):
    database = tmp_path / "restart.db"
    turn_id = str(uuid4())
    request = {"client_turn_id": turn_id, "message": "Where are we?"}
    environment = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{database.as_posix()}",
        "SERVE_FRONTEND": "false",
        "LLM_FALLBACK_PROVIDERS": "",
        "HF_HUB_OFFLINE": "1",
    }

    def run(mode):
        return subprocess.run(
            [sys.executable, "-B", "-c", _RUN_CHAT],
            cwd=Path(__file__).resolve().parents[1],
            env={**environment, "CHAT_RESTART_MODE": mode, "CHAT_RESTART_REQUEST": json.dumps(request)},
            capture_output=True, text=True, timeout=30,
        )

    interrupted = run("interrupt")
    assert interrupted.returncode == 73, interrupted.stderr
    with closing(sqlite3.connect(database)) as db:
        player = db.execute("SELECT id, character_id, role, content FROM messages").fetchall()
        assert [(row[0], row[2], row[3]) for row in player] == [(turn_id, "user", request["message"])]
        assert db.execute("SELECT reply_id FROM conversation_turns WHERE id = ?", (turn_id,)).fetchone() == (None,)
    request["character_id"] = player[0][1]

    recovered = run("recover")
    assert recovered.returncode == 0, recovered.stderr
    reply = json.loads(recovered.stdout)
    assert reply["message"] == "We reached the inn."
    assert reply["session_id"] == turn_id
    repeated = run("replay")
    assert repeated.returncode == 0, repeated.stderr
    assert json.loads(repeated.stdout) == reply
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT id, role, content FROM messages ORDER BY created_at").fetchall() == [
            (turn_id, "user", request["message"]), (f"{turn_id}-reply", "assistant", reply["message"]),
        ]
        assert db.execute("SELECT id, reply_id FROM conversation_turns").fetchall() == [(turn_id, f"{turn_id}-reply")]
