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
        # PDFs are binary: decoding them to text loses data. Use parse_bytes.
        return ImportResult(name="", errors=["PDF files must be imported from raw bytes"])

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
        # providing a title when the PDF has no explicit heading.  A labeled
        # first line (`Name:`, `Race:`, ...) is left alone so the field parser
        # can read it; a fields-only sheet therefore still has no name.
        if not MarkdownImporter.has_heading(text):
            first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
            if first_line and not MarkdownImporter.is_labeled_line(first_line):
                text = f"# {first_line}\n{text}"
        result = MarkdownImporter.parse(text)
        if not result.name:
            result.errors.append("Could not determine a character name from the PDF.")
        return result
