import os
import tempfile
import uuid
from pathlib import Path

# Set this before importing the application, so tests never target are.db.
TEST_DB_PATH = Path(tempfile.gettempdir()) / f"chatpg-tests-{uuid.uuid4()}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import Base, engine, SessionLocal


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db_session():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def client():
    return TestClient(app)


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
