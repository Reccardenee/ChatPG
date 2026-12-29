from collections import OrderedDict
from typing import Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.message import Message
from app.timeutil import iso_utc, utcnow


class WorkingMemory:
    """Short-term per-session conversation buffer, persisted to `messages`.

    Sessions are kept in LRU order and evicted beyond `max_sessions`; an
    evicted session is transparently reloaded from the database on next use.
    Messages may be marked `pinned`: both capacity eviction and prompt-budget
    trimming keep pinned turns, so an opening premise or explicit instruction
    survives pressure. Pinning is runtime-only and is not persisted.
    """

    def __init__(self, max_messages: int = 20, max_sessions: int = 200):
        self._stores: "OrderedDict[str, list[dict]]" = OrderedDict()
        self.max_messages = max_messages
        self.max_sessions = max_sessions

    def create_session(self, session_id: str) -> None:
        if session_id in self._stores:
            self._stores.move_to_end(session_id)
            return
        self._stores[session_id] = []
        while len(self._stores) > self.max_sessions:
            self._stores.popitem(last=False)

    def add_message(
        self, session_id: str, role: str, content: str,
        character_id: Optional[str] = None, scene_id: Optional[str] = None,
        db: Optional[Session] = None, pinned: bool = False,
        message_id: Optional[str] = None,
    ) -> Optional[str]:
        """Append a turn and return the persisted message id (None without a DB)."""
        timestamp = iso_utc(utcnow())
        if db is not None:
            from app.services.message import MessageService
            message = MessageService(db).add(
                session_id=session_id, role=role, content=content,
                character_id=character_id, scene_id=scene_id,
                message_id=message_id,
            )
            message_id = message.id
            timestamp = iso_utc(message.created_at)
        self._remember(session_id, {
            "id": message_id, "role": role, "content": content,
            "character_id": character_id, "scene_id": scene_id,
            "timestamp": timestamp, "pinned": pinned,
        })
        return message_id if db is not None else None

    def remember_saved(self, message: Message) -> None:
        """Mirror an already committed message in the prompt cache."""
        self._remember(message.session_id, self._snapshot(message))

    @staticmethod
    def _snapshot(message: Message) -> dict:
        return {
            "id": message.id, "role": message.role, "content": message.content,
            "character_id": message.character_id, "scene_id": message.scene_id,
            "timestamp": iso_utc(message.created_at), "pinned": False,
        }

    def _remember(self, session_id: str, message: dict) -> None:
        self.create_session(session_id)
        store = self._stores[session_id]
        store.append(message)
        # Evict the oldest unpinned turn first; drop the oldest pinned turn only
        # when every older turn is pinned. The just-added message is never the
        # eviction candidate, so the current user turn cannot be lost here.
        while len(store) > self.max_messages:
            drop = next(
                (
                    index for index, message in enumerate(store[:-1])
                    if not message.get("pinned")
                ),
                0,
            )
            del store[drop]

    def get_history(self, session_id: str, n: Optional[int] = None) -> list[dict]:
        if session_id not in self._stores:
            return []
        messages = list(self._stores[session_id])
        if n:
            messages = messages[-n:]
        return messages

    def last_message(self, session_id: str, role: str) -> Optional[dict]:
        for msg in reversed(self.get_history(session_id)):
            if msg["role"] == role:
                return msg
        return None

    def replace_last_reply(
        self, session_id: str, previous: dict, content: str, character_id: str,
        scene_id: Optional[str], db: Optional[Session],
        response_metadata: Optional[dict] = None,
    ) -> bool:
        """Save the replacement before updating the cached reply."""
        store = self._stores.get(session_id)
        created_at = utcnow()
        values = {
            "content": content, "character_id": character_id, "scene_id": scene_id,
            "timestamp": iso_utc(created_at),
        }
        if db is None:
            if not store or store[-1] is not previous:
                return False
            store[-1] = {**previous, **values}
            return True

        from app.services.message import MessageService
        reply_id = previous.get("id")
        if not reply_id or not MessageService(db).replace_last_reply(
            session_id, reply_id, previous["content"], content, character_id, scene_id, created_at,
            response_metadata,
        ):
            return False
        for index, message in enumerate(store or []):
            if message.get("id") == reply_id:
                store[index] = {**message, **values}
                break
        return True

    def pop_last_assistant(self, session_id: str, db: Optional[Session] = None) -> Optional[dict]:
        """Remove the most recent assistant turn (memory and database)."""
        store = self._stores.get(session_id)
        if not store or store[-1]["role"] != "assistant":
            return None
        removed = store.pop()
        if db is not None:
            from app.services.message import MessageService
            MessageService(db).delete_last(session_id, role="assistant")
        return removed

    def pop_last_n(self, session_id: str, n: int) -> list[dict]:
        """Remove and return the last `n` messages, oldest first.

        A non-positive `n` or an unknown session is a no-op; asking for more
        messages than the session holds empties it.
        """
        store = self._stores.get(session_id)
        if not store or n <= 0:
            return []
        removed = []
        for _ in range(min(n, len(store))):
            removed.append(store.pop())
        removed.reverse()
        return removed

    def clear(self, session_id: str) -> None:
        self._stores.pop(session_id, None)

    def load_from_db(self, session_id: str, db: Session) -> None:
        """Load persisted messages from the database into the in-memory store."""
        from app.services.message import MessageService
        messages = MessageService(db).get_recent_messages(session_id, self.max_messages)
        self.create_session(session_id)
        self._stores[session_id] = [self._snapshot(message) for message in messages]


working_memory = WorkingMemory(
    max_messages=settings.working_memory_size,
    max_sessions=settings.working_memory_max_sessions,
)
