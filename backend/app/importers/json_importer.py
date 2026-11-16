import json

from app.importers.base import Importer, ImportResult, result_from_mapping


class JsonImporter(Importer):
    @staticmethod
    def detect(content: str) -> bool:
        try:
            return isinstance(json.loads(content), dict)
        except json.JSONDecodeError:
            return False

    @staticmethod
    def parse(content: str) -> ImportResult:
        data = json.loads(content)
        if not isinstance(data, dict):
            return ImportResult(name="", errors=["JSON must be an object"])
        return result_from_mapping(data)
