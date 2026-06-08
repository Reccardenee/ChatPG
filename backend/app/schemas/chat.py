from pydantic import BaseModel
from typing import Optional


class ChatRequest(BaseModel):
    character_id: str
    message: str
    session_id: Optional[str] = None
    scene_id: Optional[str] = None
    provider: Optional[str] = None
    target_npc: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    message: str
    emotion: str = "neutral"
    intent: str = "response"
    command_type: Optional[str] = None
