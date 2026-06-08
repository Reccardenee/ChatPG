from typing import Optional

from pydantic import BaseModel


class MemoryEntry(BaseModel):
    id: str
    character_id: str
    scene_id: Optional[str] = None
    memory_type: str
    importance: float
    summary: str
    content: str = ""
    timestamp: str
