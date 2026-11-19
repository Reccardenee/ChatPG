import hashlib
import json
import math
import os
import re
import tempfile
import uuid
from pathlib import Path

# Set this before importing the application, so tests never target are.db.
TEST_DB_PATH = Path(tempfile.gettempdir()) / f"chatpg-tests-{uuid.uuid4()}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ.setdefault("LLM_PROVIDER", "koboldcpp")

import pytest
from fastapi.testclient import TestClient

from sqlalchemy import text

from app.main import app
from app.database import Base, engine, SessionLocal, ensure_schema
from app.providers.base import Provider
from app.services.embeddings import embedding_service
from app.services.memory import working_memory

EMBED_DIM = 64


def fake_embed(text: str) -> list[float]:
    """Deterministic bag-of-words embedding: texts sharing words are similar."""
    vec = [0.0] * EMBED_DIM
    for word in re.findall(r"\w+", text.lower()):
        bucket = int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBED_DIM
        vec[bucket] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


@pytest.fixture(autouse=True)
def stub_embeddings(request, monkeypatch):
    """Avoid downloading the sentence-transformers model (tests marked `slow` use it)."""
    if request.node.get_closest_marker("slow"):
        return
    monkeypatch.setattr(embedding_service, "embed", fake_embed)
    monkeypatch.setattr(embedding_service, "embed_batch", lambda texts: [fake_embed(t) for t in texts])


@pytest.fixture(autouse=True)
def setup_database():
    # FTS5 is an external-content table, so `drop_all` leaves it (and its stale
    # rowids) behind when the `memories` table is recreated. Reset it explicitly
    # so every test starts with an index that matches its own rows.
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS memories_fts"))
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def reset_working_memory():
    working_memory._stores.clear()
    yield
    working_memory._stores.clear()


@pytest.fixture
def db_session():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def client():
    return TestClient(app)


class FakeProvider(Provider):
    """Scripted LLM: answers each pipeline prompt with a configurable reply.

    Every call is recorded in `calls` so tests can assert on prompts.
    """

    name = "fake"

    def __init__(self, reply: str = "Well met, traveler.", **overrides):
        self.reply = reply
        self.responses = {
            "classify": {"intent": "in_character", "confidence": 0.95, "explanation": "roleplay"},
            "validate": {"passed": True, "issues": [], "safe_fallback": "", "emotion": "happy"},
            "convince": {"outcome": "accepted", "response_directive": "Agree reluctantly", "belief_updated": True},
            "extract": {"memories": []},
        }
        self.responses.update(overrides)
        self.calls: list[tuple[str, list[dict]]] = []

    @staticmethod
    def kind(messages: list[dict]) -> str:
        first = messages[0]["content"] if messages else ""
        if "Classify the following message" in first:
            return "classify"
        if "Validate this NPC response" in first:
            return "validate"
        if "evaluating a convincing attempt" in first:
            return "convince"
        if "Extract important memories" in first:
            return "extract"
        return "reply"

    async def generate(self, messages, *, max_tokens=None, temperature=None, json_mode=False,
                       response_schema=None, schema_name="response") -> str:
        kind = self.kind(messages)
        self.calls.append((kind, messages))
        if kind == "reply":
            self.record_usage(messages, self.reply)
            return self.reply
        value = self.responses[kind]
        if isinstance(value, Exception):
            raise value
        text = value if isinstance(value, str) else json.dumps(value)
        self.record_usage(messages, text)
        return text

    async def stream(self, messages, *, max_tokens=None, temperature=None):
        self.calls.append(("reply", messages))
        words = self.reply.split(" ")
        parts = []
        for i, word in enumerate(words):
            chunk = word if i == len(words) - 1 else word + " "
            parts.append(chunk)
            yield chunk
        self.record_usage(messages, "".join(parts))

    async def health(self) -> bool:
        return True

    def kinds(self) -> list[str]:
        return [k for k, _ in self.calls]


@pytest.fixture
def fake_provider():
    return FakeProvider()


def pytest_sessionfinish(session, exitstatus):
    # SQLite keeps a pooled connection open on Windows until the engine is
    # disposed, which otherwise prevents temporary database cleanup.
    engine.dispose()
    try:
        TEST_DB_PATH.unlink(missing_ok=True)
    except PermissionError:
        # Cleanup is best-effort only; the database is uniquely named and is
        # never the application's real database.
        pass
