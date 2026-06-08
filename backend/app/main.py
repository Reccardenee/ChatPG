from fastapi import FastAPI
from app.database import Base, engine
from app.routers import api

Base.metadata.create_all(bind=engine)

app = FastAPI(title="ARE — AI Roleplay Engine", version="0.1.0")

app.include_router(api.router)


@app.get("/health")
def health():
    return {"status": "ok"}
