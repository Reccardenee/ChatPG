from typing import Optional
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.scene import Scene
from app.schemas.scene import SceneCreate, SceneUpdate


class SceneService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, data: SceneCreate) -> Scene:
        values = data.model_dump()
        # The scene owner is always a participant.  This also makes scenes
        # created before other NPCs are added valid group-chat candidates.
        values["character_ids"] = values["character_id"]
        scene = Scene(**values)
        self.db.add(scene)
        self.db.commit()
        self.db.refresh(scene)
        return scene

    def get(self, scene_id: str) -> Optional[Scene]:
        return self.db.query(Scene).filter(Scene.id == scene_id).first()

    def list_by_character(self, character_id: str) -> list[Scene]:
        return self.db.query(Scene).filter(
            Scene.character_id == character_id
        ).order_by(Scene.created_at.desc()).all()

    def update(self, scene_id: str, data: SceneUpdate) -> Optional[Scene]:
        scene = self.get(scene_id)
        if not scene:
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(scene, key, value)
        self.db.commit()
        self.db.refresh(scene)
        return scene

    def start_scene(self, scene_id: str) -> Optional[Scene]:
        scene = self.get(scene_id)
        if not scene:
            return None
        scene.status = "active"
        self.db.commit()
        self.db.refresh(scene)
        return scene

    def end_scene(self, scene_id: str) -> Optional[Scene]:
        scene = self.get(scene_id)
        if not scene:
            return None
        scene.status = "ended"
        scene.ended_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(scene)
        return scene

    def get_active_scene(self, character_id: str) -> Optional[Scene]:
        return self.db.query(Scene).filter(
            Scene.character_id == character_id,
            Scene.status == "active",
        ).order_by(Scene.created_at.desc()).first()

    def add_character_to_scene(self, scene_id: str, character_id: str) -> Optional[Scene]:
        scene = self.get(scene_id)
        if not scene:
            return None
        existing = scene.character_ids.split(",") if scene.character_ids else []
        if character_id not in existing:
            existing.append(character_id)
            scene.character_ids = ",".join(existing)
            self.db.commit()
            self.db.refresh(scene)
        return scene

    def get_scene_characters(self, scene_id: str) -> list[str]:
        scene = self.get(scene_id)
        if not scene or not scene.character_ids:
            return []
        return [c for c in scene.character_ids.split(",") if c]
