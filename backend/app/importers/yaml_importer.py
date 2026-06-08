import yaml

from app.importers.base import Importer, ImportResult


class YamlImporter(Importer):
    @staticmethod
    def detect(content: str) -> bool:
        try:
            yaml.safe_load(content)
            return True
        except yaml.YAMLError:
            return False

    @staticmethod
    def parse(content: str) -> ImportResult:
        data = yaml.safe_load(content)
        return ImportResult(
            name=data.get("name", ""),
            race=data.get("race", ""),
            character_class=data.get("class") or data.get("character_class", ""),
            alignment=data.get("alignment", ""),
            personality=data.get("personality", {}),
        )
