from typing import Optional

from pydantic import BaseModel, Field


class SceneCreate(BaseModel):
    character_id: str = Field(min_length=1)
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


class ActiveSceneResponse(SceneResponse):
    session_id: Optional[str] = None
    last_message: Optional[str] = None


class StatsResponse(BaseModel):
    characters: int
    scenes: int
    active_scenes: int
    memories: int
    messages: int
