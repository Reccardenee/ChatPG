from app.importers.base import Importer, ImportResult


class PdfImporter(Importer):
    @staticmethod
    def detect(content: str) -> bool:
        return content.startswith("%PDF")

    @staticmethod
    def parse(content: str) -> ImportResult:
        return ImportResult(
            name="",
            errors=["PDF import is not yet implemented. Use JSON, YAML, or Markdown instead."],
        )
