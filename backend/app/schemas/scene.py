from pydantic import BaseModel
from typing import Optional


class SceneCreate(BaseModel):
    character_id: str
    name: str = ""
    description: str = ""


class SceneUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class SceneResponse(BaseModel):
    id: str
    character_id: str
    character_ids: list[str] = []
    name: str
    description: str
    status: str
    created_at: str
    ended_at: Optional[str] = None
