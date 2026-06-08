from typing import Optional
from sqlalchemy.orm import Session

from app.models.character import Character
from app.services.memory import working_memory
from app.services.router import agent_router
from app.services.inference import chat_with_character
from app.providers import get_provider
from app.providers.base import Provider


class GroupChatHandler:

    async def chat_in_scene(
        self,
        characters: list[Character],
        session_id: str,
        message: str,
        target_npc: Optional[str] = None,
        db: Optional[Session] = None,
        provider: Provider | None = None,
        scene_id: Optional[str] = None,
    ) -> str:
        if provider is None:
            provider = get_provider()

        history = working_memory.get_history(session_id)
        last_speaker = None
        if history:
            for msg in reversed(history):
                if msg.get("character_id"):
                    last_speaker = msg["character_id"]
                    break

        character = agent_router.decide(
            message=message,
            candidates=characters,
            target_npc=target_npc,
            last_speaker_id=last_speaker,
        )

        if character is None:
            return "No character available to respond."

        return await chat_with_character(
            character=character,
            session_id=session_id,
            user_message=message,
            db=db,
            provider=provider,
            scene_id=scene_id,
        )


group_chat = GroupChatHandler()
