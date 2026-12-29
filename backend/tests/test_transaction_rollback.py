import pytest
from unittest.mock import MagicMock, patch
from app.services.character import CharacterService
from app.services.scene import SceneService
from app.schemas.character import CharacterCreate, CharacterUpdate


def test_create_character_rollback_on_failure(db_session):
    mock_db = MagicMock()
    mock_db.commit.side_effect = Exception("DB error")
    service = CharacterService(mock_db)

    with pytest.raises(Exception, match="DB error"):
        service.create(CharacterCreate(name="New Name"))

    mock_db.rollback.assert_called_once()


def test_update_character_rollback_on_failure(db_session):
    mock_db = MagicMock()
    mock_db.commit.side_effect = Exception("DB error")
    service = CharacterService(mock_db)

    with pytest.raises(Exception, match="DB error"):
        service.update("any-id", CharacterUpdate(name="New Name"))

    mock_db.rollback.assert_called_once()


def test_delete_character_rollback_on_failure(db_session):
    mock_db = MagicMock()
    mock_db.commit.side_effect = Exception("DB error")
    service = CharacterService(mock_db)

    with pytest.raises(Exception, match="DB error"):
        service.delete("any-id")

    mock_db.rollback.assert_called_once()


def test_delete_scene_rollback_on_failure(db_session):
    mock_db = MagicMock()
    mock_db.commit.side_effect = Exception("DB error")
    service = SceneService(mock_db)
    service.get = MagicMock(return_value=MagicMock(id="scene-id"))

    with pytest.raises(Exception, match="DB error"):
        service.delete("scene-id")

    mock_db.rollback.assert_called_once()
