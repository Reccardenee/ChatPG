"""Isolated SQLite store and fixtures for offline evals.

The eval store is always a separate database file (default under `.research/`)
so an eval run can never touch `backend/are.db`.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401  (registers tables on Base.metadata)
from app.database import Base, ensure_schema
from app.models.character import Character
from app.models.memory import Memory
from app.services.embeddings import embedding_service

FIXTURE_TIME = datetime(2026, 1, 1, 12, 0, 0)


def open_store(path: Path) -> tuple[Engine, sessionmaker]:
    """Create a fresh eval database at `path` and return its session factory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS memories_fts"))
    Base.metadata.create_all(engine)
    ensure_schema(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, autocommit=False)


def seed_characters(db: Session, characters: list[dict[str, Any]]) -> None:
    for character in characters:
        db.add(Character(
            id=character["id"],
            name=character["name"],
            race=character.get("race", ""),
            character_class=character.get("character_class", ""),
            alignment=character.get("alignment", ""),
            personality=character.get("personality", {}),
            scope=character.get("scope", {}),
            # Evals measure roleplay quality, not guardrails; disabling the
            # runtime classifier/validator keeps generation to one LLM call.
            guardrails_config={"enabled": False},
            voice_preset="",
            voice_speed=1.0,
        ))
    db.commit()


def seed_memories(db: Session, memories: list[dict[str, Any]]) -> int:
    """Insert fixture memories; returns how many got a real embedding."""
    embedded = 0
    for index, memory in enumerate(memories):
        text = f"{memory['summary']} {memory.get('content', '')}".strip()
        vector = embedding_service.try_embed(text)
        if vector is not None:
            embedded += 1
        db.add(Memory(
            id=memory["id"],
            character_id=memory["character_id"],
            session_id=memory.get("session_id"),
            scene_id=memory.get("scene_id"),
            memory_type=memory.get("memory_type", "episodic"),
            importance=float(memory.get("importance", 0.5)),
            summary=memory["summary"],
            content=memory.get("content", ""),
            embedding=json.dumps(vector) if vector is not None else None,
            created_at=FIXTURE_TIME + timedelta(seconds=index),
        ))
    db.commit()
    return embedded


def seed_from_payload(
    db: Session, characters: list[dict[str, Any]], memories: list[dict[str, Any]]
) -> int:
    seed_characters(db, characters)
    return seed_memories(db, memories)
