from typing import Optional
from sqlalchemy.orm import Session

from app.models.character import Character
from app.services.memory import working_memory
from app.providers import get_provider
from app.providers.base import Provider


EXTRACTION_PROMPT = """Extract important memories from this conversation for {character_name}, a {character_description}.

Recent conversation:
{conversation}

For each distinct memory, return a JSON array of objects with:
- "summary": short description (10-20 words)
- "content": full detail
- "memory_type": "episodic" (events that happened), "semantic" (facts/knowledge), or "procedural" (behavior patterns)
- "importance": number 0.0 to 1.0

Return ONLY valid JSON array, no other text.
"""


class MemoryExtractionService:

    def __init__(self, provider: Optional[Provider] = None):
        self.provider = provider or get_provider()

    async def extract_from_conversation(
        self,
        character: Character,
        session_id: str,
        recent_n: int = 6,
        db: Optional[Session] = None,
        scene_id: Optional[str] = None,
    ) -> list[dict]:
        history = working_memory.get_history(session_id, n=recent_n)
        if not history:
            return []

        conversation_text = "\n".join(
            f"{m['role']}: {m['content']}" for m in history
        )

        char_desc = (
            f"a {character.race} {character.character_class} "
            f"({character.alignment})"
        )

        prompt = [
            {"role": "system", "content": EXTRACTION_PROMPT.format(
                character_name=character.name,
                character_description=char_desc,
                conversation=conversation_text,
            )},
        ]

        response = await self.provider.generate(prompt)
        memories = self._parse_response(response)

        from app.services.vector_memory import vector_memory

        stored = []
        for mem in memories:
            entry = vector_memory.add_memory(
                character_id=character.id,
                summary=mem.get("summary", ""),
                content=mem.get("content", ""),
                memory_type=mem.get("memory_type", "episodic"),
                importance=mem.get("importance", 0.5),
                session_id=session_id,
                scene_id=scene_id,
                db=db,
            )
            stored.append(entry)

        return stored

    def _parse_response(self, response: str) -> list[dict]:
        import json
        import re

        response = response.strip()
        response = re.sub(r'^```json\s*', '', response)
        response = re.sub(r'^```\s*', '', response)
        response = re.sub(r'\s*```$', '', response)

        try:
            data = json.loads(response)
            if isinstance(data, list):
                return data
            return []
        except json.JSONDecodeError:
            pass

        match = re.search(r'\[.*\]', response, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass

        return []


extraction_service = MemoryExtractionService()
