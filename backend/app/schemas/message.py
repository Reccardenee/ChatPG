from pydantic import BaseModel
from typing import Optional


class MessageResponse(BaseModel):
    id: str
    session_id: str
    scene_id: Optional[str] = None
    character_id: Optional[str] = None
    role: str
    content: str
    created_at: str


class SessionSummary(BaseModel):
    session_id: str
    character_id: str
    character_name: str
    scene_id: Optional[str] = None
    scene_name: Optional[str] = None
    last_role: str
    last_message: str
    message_count: int
    updated_at: str
