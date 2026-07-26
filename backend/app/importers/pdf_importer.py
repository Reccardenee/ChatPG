import io

from pypdf import PdfReader

from app.importers.base import Importer, ImportResult
from app.importers.markdown_importer import MarkdownImporter


class PdfImporter(Importer):
    @staticmethod
    def detect(content: str) -> bool:
        return content.startswith("%PDF")

    @staticmethod
    def parse(content: str) -> ImportResult:
        return PdfImporter.parse_bytes(content.encode("latin-1", errors="replace"))

    @staticmethod
    def parse_bytes(content: bytes) -> ImportResult:
        try:
            reader = PdfReader(io.BytesIO(content))
            text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        except Exception as exc:
            return ImportResult(name="", errors=[f"Could not read PDF: {exc}"])

        if not text:
            return ImportResult(
                name="",
                errors=["The PDF contains no extractable text. Scanned PDFs need OCR before import."],
            )

        # Character sheets vary widely.  Reuse the Markdown field parser after
        # providing a title when the PDF has no explicit heading.
        if not MarkdownImporter.detect(text):
            first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
            text = f"# {first_line}\n{text}"
        result = MarkdownImporter.parse(text)
        if not result.name:
            result.errors.append("Could not determine a character name from the PDF.")
        return result
