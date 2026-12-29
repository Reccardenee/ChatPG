from typing import Optional

from sqlalchemy.orm import Session

from app.models.memory import Memory
from app.models.message import Message
from app.models.goal import CharacterGoal
from app.models.scene import Scene
from app.schemas.scene import SceneCreate, SceneUpdate
from app.timeutil import utcnow


class SceneService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, data: SceneCreate, activate: bool = True) -> Scene:
        values = data.model_dump()
        # The scene owner is always a participant.  This also makes scenes
        # created before other NPCs are added valid group-chat candidates.
        values["character_ids"] = [values["character_id"]]
        values["status"] = "ended" if not activate else "active"
        scene = Scene(**values)
        if activate:
            self._end_other_active(data.character_id)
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

    def delete(self, scene_id: str) -> bool:
        """Delete a scene while preserving its messages and memories.

        Rows that referenced the scene keep their history but have `scene_id`
        cleared, so chat history survives scene deletion. Scene-local goals have
        no meaning outside the scene and are deleted.
        """
        scene = self.get(scene_id)
        if not scene:
            return False
        try:
            self.stage_deletion([scene], preserve_messages=True)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return True

    def stage_deletion(self, scenes: list[Scene], *, preserve_messages: bool) -> None:
        """Clean up scene references inside the caller's transaction."""
        if not scenes:
            return
        scene_ids = [scene.id for scene in scenes]
        self.db.query(CharacterGoal).filter(
            CharacterGoal.scene_id.in_(scene_ids)
        ).delete(synchronize_session=False)
        messages = self.db.query(Message).filter(Message.scene_id.in_(scene_ids))
        if preserve_messages:
            messages.update({Message.scene_id: None}, synchronize_session=False)
        else:
            messages.delete(synchronize_session=False)
        self.db.query(Memory).filter(Memory.scene_id.in_(scene_ids)).update(
            {Memory.scene_id: None}, synchronize_session=False,
        )
        for scene in scenes:
            self.db.delete(scene)

    def _end_other_active(self, character_id: str, keep_id: Optional[str] = None) -> None:
        """A character has at most one active scene at a time."""
        q = self.db.query(Scene).filter(
            Scene.character_id == character_id, Scene.status == "active",
        )
        if keep_id:
            q = q.filter(Scene.id != keep_id)
        now = utcnow()
        for other in q.all():
            other.status = "ended"
            other.ended_at = now

    def start_scene(self, scene_id: str) -> Optional[Scene]:
        scene = self.get(scene_id)
        if not scene:
            return None
        self._end_other_active(scene.character_id, keep_id=scene.id)
        scene.status = "active"
        scene.ended_at = None
        self.db.commit()
        self.db.refresh(scene)
        return scene

    def end_scene(self, scene_id: str) -> Optional[Scene]:
        scene = self.get(scene_id)
        if not scene:
            return None
        scene.status = "ended"
        scene.ended_at = utcnow()
        self.db.commit()
        self.db.refresh(scene)
        return scene

    def get_active_scene(self, character_id: str) -> Optional[Scene]:
        return self.db.query(Scene).filter(
            Scene.character_id == character_id,
            Scene.status == "active",
        ).order_by(Scene.created_at.desc()).first()

    def latest_active(self) -> Optional[Scene]:
        return self.db.query(Scene).filter(Scene.status == "active").order_by(Scene.created_at.desc()).first()

    def add_character_to_scene(self, scene_id: str, character_id: str) -> Optional[Scene]:
        scene = self.get(scene_id)
        if not scene:
            return None
        existing = list(scene.character_ids or [])
        if character_id not in existing:
            # Assign a new list so SQLAlchemy detects the JSON change.
            scene.character_ids = existing + [character_id]
            self.db.commit()
            self.db.refresh(scene)
        return scene

    def remove_character_from_scene(self, scene_id: str, character_id: str) -> Optional[Scene]:
        scene = self.get(scene_id)
        if not scene:
            return None
        if character_id == scene.character_id:
            raise ValueError("The scene owner cannot be removed")
        scene.character_ids = [c for c in (scene.character_ids or []) if c != character_id]
        self.db.commit()
        self.db.refresh(scene)
        return scene

    def get_scene_characters(self, scene_id: str) -> list[str]:
        scene = self.get(scene_id)
        if not scene:
            return []
        return [c for c in (scene.character_ids or []) if c]

    def count(self, status: Optional[str] = None) -> int:
        q = self.db.query(Scene)
        if status:
            q = q.filter(Scene.status == status)
        return q.count()
