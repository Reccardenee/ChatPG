"""Seed an isolated demo database for the user-guide screenshots.

The demo database is a throwaway file (``backend/demo.db`` by default).  It is
never the development database (``backend/are.db``) and it is rebuilt from
scratch on every run, so screenshots are deterministic.

Run from the repository root with the backend interpreter::

    backend/.venv/Scripts/python.exe scripts/demo/seed_demo.py

Environment:
    DEMO_DB_NAME   file name under backend/ (default: demo.db)
    DATABASE_URL   overrides DEMO_DB_NAME; the file is NOT deleted in that case
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

# The backend resolves relative SQLite paths against backend/, so this always
# lands beside the development database and never on top of it.
if "DATABASE_URL" not in os.environ:
    name = os.environ.get("DEMO_DB_NAME", "demo.db")
    if name in {"", "are.db", "e2e.db"}:
        raise SystemExit(f"Refusing to seed {name!r}; choose a demo file name")
    db_path = BACKEND / name
    if db_path.exists():
        db_path.unlink()
    os.environ["DATABASE_URL"] = f"sqlite:///./{name}"

# The demo backend talks to the stub provider, not a real LLM.
os.environ.setdefault("KOBOLDCPP_BASE_URL", "http://127.0.0.1:5099")
os.environ.setdefault("LLM_PROVIDER", "koboldcpp")

from app import models as _models  # noqa: E402,F401  (register every model)
from app.database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from app.models.character import Character  # noqa: E402
from app.models.document import Document, DocumentChunk, DocumentSource  # noqa: E402
from app.models.goal import CharacterGoal  # noqa: E402
from app.models.memory import Memory  # noqa: E402
from app.models.message import Message  # noqa: E402
from app.models.scene import Scene  # noqa: E402
from app.models.session import Session  # noqa: E402

UTC = timezone.utc
START = datetime(2026, 12, 1, 19, 0, tzinfo=UTC)


def at(minutes: int) -> datetime:
    return START + timedelta(minutes=minutes)


LYSANDRA = "demo-lysandra"
ALDRIC = "demo-aldric"
MIRELLE = "demo-mirelle"

INN_SCENE = "demo-scene-broken-crown"
CHAPEL_SCENE = "demo-scene-drowned-chapel"
BALL_SCENE = "demo-scene-masked-ball"
INN_SESSION = "demo-session-broken-crown"
CHAPEL_SESSION = "demo-session-drowned-chapel"

LORE_TEXT = """\
The kingdom of Valedorn sits at the mouth of the River Sable, where the old
roads meet the sea. Its capital, Crownhollow, is built in three rings: the
Harbour, the Market, and the High Court. The High Court is not a place so much
as a habit of mind — every corridor has a listener, and every favour is a debt.

House Vane has served the crown for six generations. Its current head, Duke
Edric Vane, has ruled for twenty years without a named heir. The crowned stag
was struck from the family seal after the Winter Assize, and no one at court
will say why. Those who ask too directly tend to be sent to the river district
to count grain.

The Broken Crown Inn stands on the Market ring, one street back from the
customs house. Its common room is warm, its wine is honest, and its back table
is where the Duke's couriers are said to drink. The innkeeper, Marla, keeps a
ledger of who came in wet and who left dry.

The Drowned Chapel lies downstream of the city wall, half-sunk in the marsh.
Bells are said to ring there before a storm. The river folk leave bread on the
steps and do not go inside after dark.
"""

LORE_PRIVATE = """\
Lysandra Vane is Duke Edric's illegitimate daughter. The Duke has never
acknowledged her, but he pays for her rooms at the High Court and has twice
sent her to negotiate in his name. The crowned stag was removed from the seal
after the Winter Assize, when the Duke's legitimate son drowned in the marsh.
Lysandra believes the boy was murdered. She has not told anyone this.

The letter stolen from the envoy was sealed with the old stag. That means
whoever sent it still holds the Duke's private signet, or a copy of it.
"""


def character(
    char_id: str,
    name: str,
    race: str,
    char_class: str,
    alignment: str,
    personality: dict,
    scope: dict,
    voice_preset: str,
    voice_speed: float,
    voice_style: str,
    guardrails: dict | None = None,
) -> Character:
    return Character(
        id=char_id,
        name=name,
        race=race,
        character_class=char_class,
        alignment=alignment,
        personality=personality,
        scope=scope,
        guardrails_config=guardrails or {},
        voice_preset=voice_preset,
        voice_speed=voice_speed,
        voice_style=voice_style,
        created_at=at(-60 * 24 * 30),
    )


def main() -> None:
    Base.metadata.create_all(bind=engine)
    ensure_schema()

    with SessionLocal() as db:
        # A clean slate even when DATABASE_URL was supplied externally.
        for model in (
            Message, Session, CharacterGoal, DocumentChunk, DocumentSource,
            Document, Memory, Scene, Character,
        ):
            db.query(model).delete()
        db.commit()

        db.add_all([
            character(
                LYSANDRA,
                "Lysandra Vane",
                "Human",
                "Courtier",
                "Neutral",
                {
                    "traits": "poised, watchful, dryly funny",
                    "description": (
                        "A courtier in her early thirties with ink-stained fingers and "
                        "a talent for being underestimated. She dresses plainly for the "
                        "High Court, which is itself a statement."
                    ),
                    "speech": (
                        "Low and precise. She answers questions with better questions "
                        "and never raises her voice."
                    ),
                    "ideals": "Debts should be paid, and secrets should be earned.",
                    "bonds": "Her half-brother's memory. The Vane name, though she will not say so.",
                    "flaws": "She trusts no one quickly and forgives even more slowly.",
                },
                {
                    "world_type": "The kingdom of Valedorn, a low-fantasy realm of courts, rivers and old debts",
                    "knowledge_focus": "court politics, noble houses, etiquette, law, poison lore",
                },
                "en_US-lessac-medium",
                0.98,
                "soft",
                {
                    "enabled": True,
                    "ooc_allowed": True,
                    "block_out_of_scope": False,
                    "block_meta_gaming": False,
                    "convincing_enabled": True,
                    "convincing_difficulty": "medium",
                    "strictness": 3,
                    "fail_closed": False,
                    "pii_action": "redact",
                    "dm_override": True,
                    "log_violations": True,
                    "custom_scope_rules": [
                        "Never reveal the Duke's private signet to a stranger.",
                        "Do not discuss the Winter Assize unless the player earns it.",
                    ],
                },
            ),
            character(
                ALDRIC,
                "Aldric Thorn",
                "Half-Elf",
                "Field Surgeon",
                "Lawful Good",
                {
                    "traits": "patient, blunt, quietly stubborn",
                    "description": (
                        "A field surgeon who smells of witch-hazel and river water. "
                        "He carries a leather roll of instruments and a bad shoulder "
                        "from a war he does not discuss."
                    ),
                    "speech": "Short sentences. Medical precision. No wasted courtesy.",
                    "ideals": "A wound is a promise: close it properly or do not touch it.",
                    "bonds": "The river district and the people who cannot afford the High Court's physicians.",
                    "flaws": "He works until he drops and calls it discipline.",
                },
                {
                    "world_type": "The kingdom of Valedorn, a low-fantasy realm of courts, rivers and old debts",
                    "knowledge_focus": "medicine, herbs, anatomy, surgery, river-district gossip",
                },
                "en_GB-northern_english_male-medium",
                0.94,
                "neutral",
                {"strictness": 2},
            ),
            character(
                MIRELLE,
                "Mirelle Ash",
                "Half-Elf",
                "Bard",
                "Chaotic Good",
                {
                    "traits": "curious, mischievous, impossible to offend",
                    "description": (
                        "A travelling bard with a cracked lute, a good memory for faces "
                        "and a worse memory for promises. She collects songs the way "
                        "other people collect debts."
                    ),
                    "speech": "Quick, warm, always half a joke ahead of the room.",
                    "ideals": "A story belongs to whoever tells it best.",
                    "bonds": "The drowned chapel and the song she has not finished writing.",
                    "flaws": "She will trade a secret for a better one without asking permission.",
                },
                {
                    "world_type": "The kingdom of Valedorn, a low-fantasy realm of courts, rivers and old debts",
                    "knowledge_focus": "songs, rumours, local history, festivals, river folk",
                },
                "en_US-lessac-medium",
                1.04,
                "excited",
                {"strictness": 3},
            ),
        ])
        db.flush()

        db.add_all([
            Scene(
                id=INN_SCENE,
                character_id=LYSANDRA,
                character_ids=[LYSANDRA, ALDRIC, MIRELLE],
                name="The Broken Crown Inn",
                description=(
                    "A rain-lashed night at the Broken Crown. The Duke's envoy is late, "
                    "and someone in the common room is lying."
                ),
                status="active",
                created_at=at(-180),
            ),
            Scene(
                id=CHAPEL_SCENE,
                character_id=ALDRIC,
                character_ids=[ALDRIC, LYSANDRA],
                name="The Drowned Chapel",
                description="A bell under the marsh, and a door that should stay shut.",
                status="ended",
                created_at=at(-60 * 24 * 4),
                ended_at=at(-60 * 24 * 4 + 95),
            ),
            Scene(
                id=BALL_SCENE,
                character_id=LYSANDRA,
                character_ids=[LYSANDRA, MIRELLE],
                name="The Masked Ball",
                description="A winter masque at the High Court, and a name whispered behind a mask.",
                status="ended",
                created_at=at(-60 * 24 * 9),
                ended_at=at(-60 * 24 * 9 + 210),
            ),
            Session(id=INN_SESSION, character_id=LYSANDRA, created_at=at(0), updated_at=at(18)),
            Session(id=CHAPEL_SESSION, character_id=ALDRIC, created_at=at(-60 * 24 * 4), updated_at=at(-60 * 24 * 4 + 95)),
        ])
        db.flush()

        messages = [
            ("user", None, "The rain hasn't let up. I take a seat near the hearth and ask the innkeeper if the Duke's envoy arrived before me.", 0),
            ("assistant", LYSANDRA, "*Lysandra looks up from her wine, a thin smile forming.* \"The envoy? No. Only his seal, and a boy paid to say nothing.\"", 2),
            ("narrator", None, "Somewhere above the common room, a floorboard creaks. The fire sputters, and the rain turns briefly to hail.", 9),
            ("dm", None, "Noted. The letter is still sealed in your coat.", 11),
            ("user", None, "I lower my voice. 'What was on the seal, exactly?'", 13),
            ("assistant", LYSANDRA, "*She leans closer, voice barely above the fire.* \"A crowned stag. The Duke's mark, and one that hasn't been used in twenty years.\"", 15),
            ("assistant", ALDRIC, "*Aldric sets down his cup and glances toward the door.* \"Twenty years or twenty minutes, it's still a bad night to be carrying it. Keep your coat closed.\"", 18),
        ]
        db.add_all([
            Message(
                id=f"demo-msg-inn-{index}",
                session_id=INN_SESSION,
                scene_id=INN_SCENE,
                character_id=character_id,
                role=role,
                content=content,
                created_at=at(minute),
            )
            for index, (role, character_id, content, minute) in enumerate(messages, start=1)
        ])

        chapel_messages = [
            ("user", None, "We stand at the chapel steps. I ask Aldric if he believes the bell is real.", -60 * 24 * 4 + 40),
            ("assistant", ALDRIC, "*He does not look at the water.* \"I believe the marsh carries sound. I believe people hear what they came to hear. Neither of those is a bell.\"", -60 * 24 * 4 + 45),
            ("narrator", None, "The door below the waterline is open. It was not open yesterday.", -60 * 24 * 4 + 50),
            ("dm", None, "Scene ended. The chapel will keep until you come back with a lantern.", -60 * 24 * 4 + 95),
        ]
        db.add_all([
            Message(
                id=f"demo-msg-chapel-{index}",
                session_id=CHAPEL_SESSION,
                scene_id=CHAPEL_SCENE,
                character_id=character_id,
                role=role,
                content=content,
                created_at=at(minute),
            )
            for index, (role, character_id, content, minute) in enumerate(chapel_messages, start=1)
        ])

        db.add_all([
            Memory(
                id="demo-memory-1",
                character_id=LYSANDRA,
                session_id=INN_SESSION,
                scene_id=INN_SCENE,
                memory_type="semantic",
                importance=0.9,
                summary="The Duke's envoy is overdue; only his seal has arrived at the Broken Crown.",
                content="A boy delivered the envoy's seal to the inn but would not say where the envoy is.",
                created_at=at(16),
            ),
            Memory(
                id="demo-memory-2",
                character_id=LYSANDRA,
                session_id=INN_SESSION,
                scene_id=INN_SCENE,
                memory_type="episodic",
                importance=0.6,
                summary="The player noticed Lysandra's unease when the envoy was mentioned.",
                content="Lysandra's hands tightened on her glass before she answered.",
                created_at=at(7),
            ),
            Memory(
                id="demo-memory-3",
                character_id=LYSANDRA,
                memory_type="procedural",
                importance=0.8,
                summary="At court, never answer a direct question about the Duke's family.",
                content="Deflect with a question about the asker's own house, then change the subject.",
                created_at=at(-60 * 24 * 10),
            ),
            Memory(
                id="demo-memory-4",
                character_id=LYSANDRA,
                memory_type="semantic",
                importance=0.95,
                summary="Lysandra is the Duke's illegitimate daughter and has been quietly protecting his heir.",
                content="She believes the Duke's legitimate son was murdered at the Winter Assize.",
                secret=True,
                created_at=at(-60 * 24 * 20),
            ),
            Memory(
                id="demo-memory-5",
                character_id=ALDRIC,
                memory_type="semantic",
                importance=0.7,
                summary="Aldric lost his brother to the fever that swept the river district.",
                content="He still keeps his brother's instrument roll in his satchel.",
                created_at=at(-60 * 24 * 12),
            ),
            Memory(
                id="demo-memory-6",
                character_id=MIRELLE,
                memory_type="episodic",
                importance=0.5,
                summary="Mirelle heard a bell under the marsh and has been trying to write it down ever since.",
                created_at=at(-60 * 24 * 6),
            ),
        ])

        db.add_all([
            CharacterGoal(
                id="demo-goal-1",
                character_id=LYSANDRA,
                scene_id=INN_SCENE,
                text="Find out who intercepted the envoy's letter before the Duke does.",
                priority="high",
                secret=True,
                status="active",
                created_at=at(-170),
                updated_at=at(-170),
            ),
            CharacterGoal(
                id="demo-goal-2",
                character_id=LYSANDRA,
                scene_id=None,
                text="Keep the Duke's secret from the High Court.",
                priority="normal",
                secret=True,
                status="active",
                created_at=at(-60 * 24 * 20),
                updated_at=at(-60 * 24 * 20),
            ),
            CharacterGoal(
                id="demo-goal-3",
                character_id=ALDRIC,
                scene_id=None,
                text="Treat the fever in the river district before winter closes the roads.",
                priority="high",
                secret=False,
                status="active",
                created_at=at(-60 * 24 * 9),
                updated_at=at(-60 * 24 * 9),
            ),
            CharacterGoal(
                id="demo-goal-4",
                character_id=MIRELLE,
                scene_id=None,
                text="Finish the song the drowned chapel is named for.",
                priority="low",
                secret=False,
                status="active",
                created_at=at(-60 * 24 * 5),
                updated_at=at(-60 * 24 * 5),
            ),
        ])

        chunks = [
            ("chars 0-720", LORE_TEXT[:720].strip()),
            ("chars 680-1420", LORE_TEXT[680:1420].strip()),
            ("chars 1380-2100", LORE_TEXT[1380:].strip()),
        ]
        db.add_all([
            Document(
                id="demo-doc-1",
                character_id=LYSANDRA,
                title="The Kingdom of Valedorn — Setting Notes",
                content=LORE_TEXT,
                content_chars=len(LORE_TEXT),
                chunk_count=len(chunks),
                status="ready",
                source_kind="paste",
                source_name="Setting notes",
                source_mime="text/plain",
                secret=False,
                created_at=at(-60 * 24 * 15),
            ),
            Document(
                id="demo-doc-2",
                character_id=LYSANDRA,
                title="The Duke's Household — Private Notes",
                content=LORE_PRIVATE,
                content_chars=len(LORE_PRIVATE),
                chunk_count=1,
                status="ready",
                source_kind="paste",
                source_name="Private notes",
                source_mime="text/plain",
                secret=True,
                created_at=at(-60 * 24 * 14),
            ),
        ])
        db.flush()
        db.add_all([
            DocumentChunk(
                id=f"demo-chunk-1-{index}",
                document_id="demo-doc-1",
                character_id=LYSANDRA,
                chunk_index=index,
                locator=locator,
                text=text,
                created_at=at(-60 * 24 * 15),
            )
            for index, (locator, text) in enumerate(chunks)
        ])
        db.add(
            DocumentChunk(
                id="demo-chunk-2-0",
                document_id="demo-doc-2",
                character_id=LYSANDRA,
                chunk_index=0,
                locator="chars 0-560",
                text=LORE_PRIVATE.strip(),
                created_at=at(-60 * 24 * 14),
            )
        )
        db.add_all([
            DocumentSource(
                id="demo-source-1",
                document_id="demo-doc-1",
                kind="paste",
                name="Setting notes",
                mime_type="text/plain",
                byte_size=len(LORE_TEXT.encode("utf-8")),
                sha256="0" * 64,
                created_at=at(-60 * 24 * 15),
            ),
            DocumentSource(
                id="demo-source-2",
                document_id="demo-doc-2",
                kind="paste",
                name="Private notes",
                mime_type="text/plain",
                byte_size=len(LORE_PRIVATE.encode("utf-8")),
                sha256="1" * 64,
                created_at=at(-60 * 24 * 14),
            ),
        ])

        db.commit()

    print(f"Seeded demo database: {engine.url}")
    print(f"  characters: {LYSANDRA}, {ALDRIC}, {MIRELLE}")
    print(f"  scene: {INN_SCENE}  session: {INN_SESSION}")


if __name__ == "__main__":
    main()
