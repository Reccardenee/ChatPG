import json

from app.importers.base import Importer, ImportResult


class JsonImporter(Importer):
    @staticmethod
    def detect(content: str) -> bool:
        try:
            json.loads(content)
            return True
        except json.JSONDecodeError:
            return False

    @staticmethod
    def parse(content: str) -> ImportResult:
        data = json.loads(content)
        return ImportResult(
            name=data.get("name", ""),
            race=data.get("race", ""),
            character_class=data.get("class") or data.get("character_class", ""),
            alignment=data.get("alignment", ""),
            personality=data.get("personality", {}),
        )
