from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    character_id: str
    message: str = Field(min_length=1, max_length=8000)
    session_id: Optional[str] = None
    scene_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = Field(default=None, max_length=200)
    target_npc: Optional[str] = None
    client_turn_id: Optional[UUID] = None


class UsageInfo(BaseModel):
    """Token usage for one chat request.

    `source` is `provider` when every counted call reported both counts,
    `estimated` when every call used the char/4 fallback, and `mixed` otherwise.
    """

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    calls: int = 0
    source: str = "estimated"


class ChatResponse(BaseModel):
    session_id: str
    message: str
    emotion: str = "neutral"
    intent: str = "in_character"
    command_type: Optional[str] = None
    # Who answered (differs from the request's character in group scenes).
    character_id: Optional[str] = None
    character_name: Optional[str] = None
    # Why the speaker selector chose them (e.g. "explicit target"), so group
    # scenes can explain the choice instead of guessing.
    speaker_reason: Optional[str] = None
    # Set when the scene changed (e.g. `/scene set`), so clients can follow.
    scene_id: Optional[str] = None
    # Provider/model that handled the turn.  Set even when a guardrail answered,
    # because the classifier runs on the same provider; `guardrail_blocked`
    # tells clients the reply is a canned fallback rather than generation.
    provider: Optional[str] = None
    model: Optional[str] = None
    # True when a guardrail answered instead of the character (the reply is a
    # canned fallback and `intent` names the category that fired).
    guardrail_blocked: bool = False
    # True when the explicitly configured fallback chain answered after the
    # primary provider failed.  Never true when the request named a provider.
    fallback_used: bool = False
    usage: Optional[UsageInfo] = None


class ProviderInfo(BaseModel):
    name: str
    default: bool
