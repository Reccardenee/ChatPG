from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.guardrails import GuardrailsConfig
from app.services.tts_style import STYLE_NAMES

VOICE_PATTERN = r"^$|^[a-z]{2,3}_[A-Z]{2}-[A-Za-z0-9_]+-(x_low|low|medium|high)$"
VOICE_STYLE_PATTERN = r"^$|^(" + "|".join(STYLE_NAMES) + r")$"


def _validate_guardrails(value: Optional[dict]) -> Optional[dict]:
    """Reject unknown/ill-typed guardrail settings and fill in defaults."""
    if value is None:
        return None
    return GuardrailsConfig(**value).model_dump()


class CharacterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    race: str = ""
    character_class: str = ""
    alignment: str = ""
    personality: dict = {}
    scope: dict = {}
    guardrails_config: dict = {}
    voice_preset: str = Field("", pattern=VOICE_PATTERN)
    voice_speed: float = Field(1.0, ge=0.25, le=4.0)
    voice_style: str = Field("", pattern=VOICE_STYLE_PATTERN)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("guardrails_config")
    @classmethod
    def _guardrails(cls, value: dict) -> dict:
        return _validate_guardrails(value) if value else {}


class CharacterUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    race: Optional[str] = None
    character_class: Optional[str] = None
    alignment: Optional[str] = None
    personality: Optional[dict] = None
    scope: Optional[dict] = None
    guardrails_config: Optional[dict] = None
    voice_preset: Optional[str] = Field(None, pattern=VOICE_PATTERN)
    voice_speed: Optional[float] = Field(None, ge=0.25, le=4.0)
    voice_style: Optional[str] = Field(None, pattern=VOICE_STYLE_PATTERN)

    @field_validator("guardrails_config")
    @classmethod
    def _guardrails(cls, value: Optional[dict]) -> Optional[dict]:
        return _validate_guardrails(value)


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
    voice_speed: float
    voice_style: str
    created_at: str
