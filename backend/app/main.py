import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from app import models as _models  # noqa: F401  (register every model on Base.metadata)
from app.config import settings
from app.database import Base, engine, ensure_schema
from app.routers import api, voice

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _migrate() -> None:
    """Lightweight in-place upgrades for databases created by older versions."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "characters" in tables:
            cols = {c["name"] for c in inspector.get_columns("characters")}
            if "voice_preset" not in cols:
                conn.execute(text("ALTER TABLE characters ADD COLUMN voice_preset VARCHAR DEFAULT ''"))
            if "voice_speed" not in cols:
                conn.execute(text("ALTER TABLE characters ADD COLUMN voice_speed FLOAT DEFAULT 1.0"))
            if "voice_style" not in cols:
                conn.execute(text("ALTER TABLE characters ADD COLUMN voice_style VARCHAR DEFAULT ''"))
            # Older versions stored the speed as text ("" or "1.0").
            conn.execute(text(
                "UPDATE characters SET voice_speed = 1.0 "
                "WHERE voice_speed IS NULL OR TRIM(CAST(voice_speed AS VARCHAR)) = ''"
            ))
            if engine.dialect.name == "sqlite":
                conn.execute(text(
                    "UPDATE characters SET voice_speed = CAST(voice_speed AS REAL) "
                    "WHERE typeof(voice_speed) = 'text'"
                ))

        if "scenes" in tables:
            # Older versions stored participants as a comma-separated string.
            rows = conn.execute(text("SELECT id, character_ids FROM scenes")).fetchall()
            for scene_id, raw in rows:
                if raw is None or (isinstance(raw, str) and raw.lstrip().startswith("[")):
                    continue
                ids = [c for c in str(raw).split(",") if c]
                conn.execute(
                    text("UPDATE scenes SET character_ids = :ids WHERE id = :id"),
                    {"ids": json.dumps(ids), "id": scene_id},
                )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    _migrate()
    yield


app = FastAPI(title="ARE — AI Roleplay Engine", version="0.5.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api.router)
app.include_router(voice.router)
