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
