from typing import Optional

from sqlalchemy.orm import Session

from app.models.character import Character
from app.schemas.character import CharacterCreate, CharacterUpdate


class CharacterService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, data: CharacterCreate) -> Character:
        char = Character(**data.model_dump())
        self.db.add(char)
        self.db.commit()
        self.db.refresh(char)
        return char

    def get(self, character_id: str) -> Optional[Character]:
        return self.db.query(Character).filter(Character.id == character_id).first()

    def list_all(self) -> list[Character]:
        return self.db.query(Character).order_by(Character.created_at.desc()).all()

    def update(self, character_id: str, data: CharacterUpdate) -> Optional[Character]:
        char = self.get(character_id)
        if not char:
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(char, key, value)
        self.db.commit()
        self.db.refresh(char)
        return char

    def delete(self, character_id: str) -> bool:
        char = self.get(character_id)
        if not char:
            return False
        self.db.delete(char)
        self.db.commit()
        return True
