from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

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
)


def ensure_schema(bind: Engine | None = None) -> list[str]:
    """Add missing memory-validity columns to an existing database.

    Idempotent and safe to call on every startup. SQLAlchemy's inspector uses
    SQLite's `PRAGMA table_info` (and the equivalent on other backends), so no
    SQLite-only SQL is needed for the column check. Returns the columns added.
    """
    target = bind or engine
    inspector = inspect(target)
    if "memories" not in inspector.get_table_names():
        return []

    present = {column["name"] for column in inspector.get_columns("memories")}
    added: list[str] = []
    with target.begin() as conn:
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
    return added


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
