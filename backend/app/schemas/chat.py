from typing import Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    character_id: str
    message: str = Field(min_length=1, max_length=8000)
    session_id: Optional[str] = None
    scene_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = Field(default=None, max_length=200)
    target_npc: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    message: str
    emotion: str = "neutral"
    intent: str = "in_character"
    command_type: Optional[str] = None
    # Who answered (differs from the request's character in group scenes).
    character_id: Optional[str] = None
    character_name: Optional[str] = None
    # Set when the scene changed (e.g. `/scene set`), so clients can follow.
    scene_id: Optional[str] = None


class ProviderInfo(BaseModel):
    name: str
    default: bool
