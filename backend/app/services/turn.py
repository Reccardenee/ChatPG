from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.message import Message
from app.models.turn import ConversationTurn


class TurnService:
    def __init__(self, db: Session):
        self.db = db

    def get(self, turn_id: str) -> ConversationTurn | None:
        return self.db.get(ConversationTurn, turn_id)

    def start(
        self, player: Message, requested_character_id: str, speaker_reason: str,
        *, legacy: bool = False, reply_id: str | None = None,
    ) -> None:
        """Commit a new player message and its pending turn together."""
        try:
            if not legacy:
                self.db.add(player)
                self.db.flush()
            self.db.add(ConversationTurn(
                id=player.id, requested_character_id=requested_character_id,
                speaker_reason=speaker_reason, reply_id=reply_id,
            ))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def finish(self, turn_id: str, reply: Message, metadata: dict) -> bool:
        """Publish the reply once, provided this turn still ends the transcript."""
        latest_id = select(Message.id).where(Message.session_id == reply.session_id).order_by(
            Message.created_at.desc(), Message.id.desc(),
        ).limit(1).scalar_subquery()
        try:
            changed = self.db.execute(update(ConversationTurn).where(
                ConversationTurn.id == turn_id,
                ConversationTurn.reply_id.is_(None),
                ConversationTurn.id == latest_id,
                select(Message.id).where(Message.id == turn_id, Message.scene_id == reply.scene_id).exists(),
            ).values(reply_id=reply.id, response_metadata=metadata).execution_options(synchronize_session=False))
            if changed.rowcount != 1:
                self.db.rollback()
                return False
            # The reply FK is checked at commit, after both rows are written.
            self.db.add(reply)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return True
