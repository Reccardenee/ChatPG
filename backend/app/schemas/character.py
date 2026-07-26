from pydantic import BaseModel
from typing import Optional


class CharacterCreate(BaseModel):
    name: str
    race: str = ""
    character_class: str = ""
    alignment: str = ""
    personality: dict = {}
    scope: dict = {}
    guardrails_config: dict = {}
    voice_preset: str = ""
    voice_speed: str = "1.0"


class CharacterUpdate(BaseModel):
    name: Optional[str] = None
    race: Optional[str] = None
    character_class: Optional[str] = None
    alignment: Optional[str] = None
    personality: Optional[dict] = None
    scope: Optional[dict] = None
    guardrails_config: Optional[dict] = None
    voice_preset: Optional[str] = None
    voice_speed: Optional[str] = None


class CharacterResponse(BaseModel):
    id: str
    name: str
    race: str
    character_class: str
    alignment: str
    personality: dict
    scope: dict
    guardrails_config: dict
    voice_preset: str
    voice_speed: str
    created_at: str
