from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

GoalPriority = Literal["low", "normal", "high"]
GoalStatus = Literal["active", "achieved", "abandoned"]


class CharacterGoalCreate(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    # None means the goal persists across scenes.
    scene_id: Optional[str] = None
    priority: GoalPriority = "normal"
    secret: bool = True

    @field_validator("text")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("Goal text is required")
        return text


class CharacterGoalUpdate(BaseModel):
    text: Optional[str] = Field(None, min_length=1, max_length=500)
    priority: Optional[GoalPriority] = None
    status: Optional[GoalStatus] = None
    secret: Optional[bool] = None

    @field_validator("text")
    @classmethod
    def _non_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        text = value.strip()
        if not text:
            raise ValueError("Goal text is required")
        return text


class CharacterGoalResponse(BaseModel):
    id: str
    character_id: str
    scene_id: Optional[str] = None
    text: str
    priority: str
    secret: bool
    status: str
    created_at: str
    updated_at: str
