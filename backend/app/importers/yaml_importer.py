import yaml

from app.importers.base import Importer, ImportResult, result_from_mapping


class YamlImporter(Importer):
    @staticmethod
    def detect(content: str) -> bool:
        # Almost any text is valid YAML (a plain string), so only accept
        # documents that are a mapping with a name-like key.
        try:
            data = yaml.safe_load(content)
        except yaml.YAMLError:
            return False
        return isinstance(data, dict) and "name" in data

    @staticmethod
    def parse(content: str) -> ImportResult:
        try:
            data = yaml.safe_load(content)
        except yaml.YAMLError as exc:
            return ImportResult(name="", errors=[f"Invalid YAML: {exc}"])
        if not isinstance(data, dict):
            return ImportResult(name="", errors=["YAML must be a mapping"])
        return result_from_mapping(data)
