from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from app.database import Base, engine
from app.routers import api, voice

Base.metadata.create_all(bind=engine)


def _migrate():
    inspector = inspect(engine)
    cols = {c["name"] for c in inspector.get_columns("characters")}
    with engine.connect() as conn:
        for col, col_type in [("voice_preset", "VARCHAR"), ("voice_speed", "VARCHAR")]:
            if col not in cols:
                conn.execute(text(f"ALTER TABLE characters ADD COLUMN {col} {col_type} DEFAULT ''"))
        conn.commit()


_migrate()

app = FastAPI(title="ARE — AI Roleplay Engine", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api.router)
app.include_router(voice.router)


@app.get("/health")
def health():
    return {"status": "ok"}
