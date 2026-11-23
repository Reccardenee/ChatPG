from typing import Optional

from sqlalchemy.orm import Session

from app.models.character import Character
from app.models.document import Document, DocumentChunk, DocumentSource
from app.models.goal import CharacterGoal
from app.models.memory import Memory
from app.models.message import Message
from app.models.scene import Scene
from app.schemas.character import CharacterCreate, CharacterUpdate


class CharacterService:
    def __init__(self, db: Session):
        self.db = db

    def _commit(self) -> None:
        """Commit the current unit of work, rolling back and re-raising on failure."""
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def create(self, data: CharacterCreate) -> Character:
        char = Character(**data.model_dump())
        self.db.add(char)
        self._commit()
        self.db.refresh(char)
        return char

    def get(self, character_id: str) -> Optional[Character]:
        return self.db.query(Character).filter(Character.id == character_id).first()

    def find_by_name(self, name: str) -> Optional[Character]:
        return self.db.query(Character).filter(Character.name.ilike(name)).first()

    def resolve(self, ref: str) -> Optional[Character]:
        """Look a character up by id, falling back to a case-insensitive name."""
        return self.get(ref) or self.find_by_name(ref)

    def list_all(self) -> list[Character]:
        return self.db.query(Character).order_by(Character.created_at.desc()).all()

    def count(self) -> int:
        return self.db.query(Character).count()

    def update(self, character_id: str, data: CharacterUpdate) -> Optional[Character]:
        char = self.get(character_id)
        if not char:
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(char, key, value)
        self._commit()
        self.db.refresh(char)
        return char

    def delete(self, character_id: str) -> bool:
        """Delete a character together with its scenes, messages, memories and
        documents, and remove it from other characters' scenes."""
        char = self.get(character_id)
        if not char:
            return False
        self.db.query(DocumentChunk).filter(
            DocumentChunk.character_id == character_id
        ).delete(synchronize_session=False)
        document_ids = [
            row[0]
            for row in self.db.query(Document.id)
            .filter(Document.character_id == character_id)
            .all()
        ]
        if document_ids:
            self.db.query(DocumentSource).filter(
                DocumentSource.document_id.in_(document_ids)
            ).delete(synchronize_session=False)
        self.db.query(Document).filter(
            Document.character_id == character_id
        ).delete(synchronize_session=False)
        self.db.query(Memory).filter(Memory.character_id == character_id).delete(synchronize_session=False)
        self.db.query(Message).filter(Message.character_id == character_id).delete(synchronize_session=False)
        self.db.query(CharacterGoal).filter(
            CharacterGoal.character_id == character_id
        ).delete(synchronize_session=False)
        owned = self.db.query(Scene).filter(Scene.character_id == character_id).all()
        owned_ids = [s.id for s in owned]
        if owned_ids:
            self.db.query(Message).filter(Message.scene_id.in_(owned_ids)).delete(synchronize_session=False)
            self.db.query(CharacterGoal).filter(
                CharacterGoal.scene_id.in_(owned_ids)
            ).delete(synchronize_session=False)
        for scene in owned:
            self.db.delete(scene)
        for scene in self.db.query(Scene).filter(Scene.character_id != character_id).all():
            ids = scene.character_ids or []
            if character_id in ids:
                scene.character_ids = [c for c in ids if c != character_id]
        self.db.delete(char)
        self._commit()
        return True
