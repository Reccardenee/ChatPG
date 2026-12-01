import logging

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

logger = logging.getLogger(__name__)

_is_sqlite = settings.database_url.startswith("sqlite")

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Columns added after the first release of the memories table. `create_all`
# creates them on new databases but never alters an existing table, and the
# project deliberately has no Alembic dependency.
_MEMORY_ADDITIONS = (
    ("valid_from", "TIMESTAMP"),
    ("valid_to", "TIMESTAMP"),
    ("superseded_by", "VARCHAR"),
    ("source_message_id", "VARCHAR"),
    ("source", "VARCHAR"),
    ("trust", "VARCHAR"),
    ("source_document_id", "VARCHAR"),
    ("secret", "BOOLEAN DEFAULT 0"),
)

_DOCUMENT_ADDITIONS = (
    ("secret", "BOOLEAN DEFAULT 0"),
)


_FTS_DDL = (
    (
        "memories_fts",
        "CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5("
        "summary, content, "
        "content='memories', content_rowid='rowid', "
        "tokenize='unicode61 remove_diacritics 2'"
        ")",
    ),
    (
        "memories_ai",
        "CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN "
        "INSERT INTO memories_fts(rowid, summary, content) "
        "VALUES (new.rowid, new.summary, new.content); END",
    ),
    (
        "memories_ad",
        "CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN "
        "INSERT INTO memories_fts(memories_fts, rowid, summary, content) "
        "VALUES ('delete', old.rowid, old.summary, old.content); END",
    ),
    (
        "memories_au",
        "CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN "
        "INSERT INTO memories_fts(memories_fts, rowid, summary, content) "
        "VALUES ('delete', old.rowid, old.summary, old.content); "
        "INSERT INTO memories_fts(rowid, summary, content) "
        "VALUES (new.rowid, new.summary, new.content); END",
    ),
)


def _ensure_fts(conn) -> bool:
    """Create the FTS5 index and its sync triggers when they are missing.

    External-content FTS5 keeps the text in `memories` and only stores the
    inverted index. Triggers are the sync mechanism, so service writes, eval
    seeding and direct SQL all update the index. A rebuild is only needed when
    the table or a trigger was just created; on an already-migrated database the
    index is current.

    Returns False when the SQLite build has no FTS5. Retrieval then falls back
    to vector-only scoring instead of failing.
    """
    existing = {
        row[0] for row in conn.execute(text(
            "SELECT name FROM sqlite_master WHERE type IN ('table','trigger') "
            "AND name IN ('memories_fts','memories_ai','memories_ad','memories_au')"
        ))
    }
    rebuild = "memories_fts" not in existing or any(
        name not in existing for name in ("memories_ai", "memories_ad", "memories_au")
    )
    try:
        for _name, ddl in _FTS_DDL:
            conn.execute(text(ddl))
        if rebuild:
            # Existing rows predate the index (or the triggers were missing).
            conn.execute(text(
                "INSERT INTO memories_fts(memories_fts) VALUES ('rebuild')"
            ))
    except OperationalError:
        logger.warning(
            "SQLite FTS5 is unavailable; hybrid retrieval will use vector-only "
            "scoring. Rebuild Python/SQLite with FTS5 enabled to turn it on.",
            exc_info=True,
        )
        return False
    return True


def ensure_schema(bind: Engine | None = None) -> list[str]:
    """Add missing memory/document columns and the P1-7 FTS5 index.

    Idempotent and safe to call on every startup. SQLAlchemy's inspector uses
    SQLite's `PRAGMA table_info` (and the equivalent on other backends), so no
    SQLite-only SQL is needed for the column check. Returns the columns added.
    """
    target = bind or engine
    inspector = inspect(target)
    tables = set(inspector.get_table_names())
    added: list[str] = []
    with target.begin() as conn:
        if "memories" in tables:
            present = {column["name"] for column in inspector.get_columns("memories")}
            for name, ddl in _MEMORY_ADDITIONS:
                if name in present:
                    continue
                conn.execute(text(f"ALTER TABLE memories ADD COLUMN {name} {ddl}"))
                added.append(name)
            if "valid_from" in added:
                # Rows created before validity metadata were valid from creation.
                conn.execute(text(
                    "UPDATE memories SET valid_from = COALESCE(created_at, CURRENT_TIMESTAMP) "
                    "WHERE valid_from IS NULL"
                ))
            if "source" in added:
                # Legacy rows have no provenance; label them explicitly instead of
                # guessing that they came from extraction.
                conn.execute(text(
                    "UPDATE memories SET source = 'unknown' WHERE source IS NULL"
                ))
            if "trust" in added:
                conn.execute(text(
                    "UPDATE memories SET trust = 'untrusted' WHERE trust IS NULL"
                ))
            if "secret" in added:
                conn.execute(text(
                    "UPDATE memories SET secret = 0 WHERE secret IS NULL"
                ))
            if target.dialect.name == "sqlite" and {"summary", "content"} <= present | set(added):
                _ensure_fts(conn)
        if "documents" in tables:
            present = {column["name"] for column in inspector.get_columns("documents")}
            for name, ddl in _DOCUMENT_ADDITIONS:
                if name in present:
                    continue
                conn.execute(text(f"ALTER TABLE documents ADD COLUMN {name} {ddl}"))
                added.append(name)
            if "secret" in added:
                conn.execute(text(
                    "UPDATE documents SET secret = 0 WHERE secret IS NULL"
                ))
    return added


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
