from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.goal import CharacterGoal
from app.schemas.goal import CharacterGoalCreate, CharacterGoalUpdate
from app.services.scene import SceneService

_PRIORITY_RANK = {"high": 3, "normal": 2, "low": 1}


class GoalError(ValueError):
    """A goal request that is invalid in the current state."""


def _sort_key(goal: CharacterGoal) -> tuple:
    created = goal.created_at or datetime.min
    return (-_PRIORITY_RANK.get(goal.priority or "normal", 2), -created.timestamp())


class GoalService:
    def __init__(self, db: Session):
        self.db = db

    def list(
        self,
        character_id: str,
        scene_id: Optional[str] = None,
        include_inactive: bool = False,
    ) -> list[CharacterGoal]:
        """Goals for a character, optionally limited to a scene and lasting state.

        With a scene id, the result is the goals that apply in that scene:
        scene-local goals plus persistent goals. Without one, every goal,
        including scene-local ones from any scene, is returned.
        """
        q = self.db.query(CharacterGoal).filter(
            CharacterGoal.character_id == character_id
        )
        if scene_id:
            q = q.filter(
                (CharacterGoal.scene_id == scene_id)
                | (CharacterGoal.scene_id.is_(None))
            )
        if not include_inactive:
            q = q.filter(CharacterGoal.status == "active")
        return sorted(q.all(), key=_sort_key)

    def create(self, character_id: str, data: CharacterGoalCreate) -> CharacterGoal:
        if data.scene_id:
            self._require_participant(data.scene_id, character_id)
        goal = CharacterGoal(
            character_id=character_id,
            scene_id=data.scene_id,
            text=data.text,
            priority=data.priority,
            secret=data.secret,
        )
        self.db.add(goal)
        self._commit()
        self.db.refresh(goal)
        return goal

    def get(self, goal_id: str) -> Optional[CharacterGoal]:
        return self.db.query(CharacterGoal).filter(CharacterGoal.id == goal_id).first()

    def update(self, goal_id: str, data: CharacterGoalUpdate) -> Optional[CharacterGoal]:
        goal = self.get(goal_id)
        if not goal:
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(goal, key, value)
        self._commit()
        self.db.refresh(goal)
        return goal

    def delete(self, goal_id: str) -> bool:
        goal = self.get(goal_id)
        if not goal:
            return False
        self.db.delete(goal)
        self._commit()
        return True

    def active_for_prompt(
        self, character_id: str, scene_id: Optional[str] = None, limit: int = 8
    ) -> list[CharacterGoal]:
        """Active goals for the current turn: scene-local goals first."""
        goals = self.list(character_id, scene_id=scene_id)
        goals.sort(
            key=lambda goal: (
                0 if goal.scene_id else 1,
                *_sort_key(goal),
            )
        )
        return goals[:limit]

    def delete_for_character(self, character_id: str) -> None:
        self.db.query(CharacterGoal).filter(
            CharacterGoal.character_id == character_id
        ).delete(synchronize_session=False)

    def delete_for_scenes(self, scene_ids: list[str]) -> None:
        if not scene_ids:
            return
        self.db.query(CharacterGoal).filter(
            CharacterGoal.scene_id.in_(scene_ids)
        ).delete(synchronize_session=False)

    def _require_participant(self, scene_id: str, character_id: str) -> None:
        scene = SceneService(self.db).get(scene_id)
        if not scene:
            raise GoalError("Scene not found")
        if character_id not in (scene.character_ids or []) and scene.character_id != character_id:
            raise GoalError("Character is not a participant in this scene")

    def _commit(self) -> None:
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
