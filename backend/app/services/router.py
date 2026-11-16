import re
from typing import Optional
from app.models.character import Character


class AgentRouter:

    def decide(
        self,
        message: str,
        candidates: list[Character],
        target_npc: Optional[str] = None,
        last_speaker_id: Optional[str] = None,
    ) -> Optional[Character]:
        if not candidates:
            return None

        if target_npc:
            for c in candidates:
                if c.id == target_npc or target_npc.lower() in c.name.lower():
                    return c

        for c in candidates:
            if re.search(r'\b' + re.escape(c.name) + r'\b', message, re.IGNORECASE):
                return c

        if last_speaker_id:
            for c in candidates:
                if c.id == last_speaker_id:
                    return c

        return candidates[0]


agent_router = AgentRouter()
