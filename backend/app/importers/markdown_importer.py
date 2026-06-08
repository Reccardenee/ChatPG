import re

from app.importers.base import Importer, ImportResult


class MarkdownImporter(Importer):
    @staticmethod
    def detect(content: str) -> bool:
        return bool(re.search(r'^#+\s+\w+', content, re.MULTILINE))

    @staticmethod
    def parse(content: str) -> ImportResult:
        name = ""
        race = ""
        char_class = ""
        alignment = ""
        personality = {}

        for line in content.split("\n"):
            stripped = line.strip()
            lower = stripped.lower()
            if stripped.startswith("# "):
                name = stripped[2:].strip()
            elif lower.startswith("race") or lower.startswith("**race"):
                race = _extract_value(stripped)
            elif lower.startswith("class") or lower.startswith("**class"):
                char_class = _extract_value(stripped)
            elif lower.startswith("alignment") or lower.startswith("**alignment"):
                alignment = _extract_value(stripped)
            elif "- **" in stripped and ":** " in stripped:
                key, val = stripped.strip("-* ").split(":** ", 1)
                personality[key.strip()] = val.strip()

        return ImportResult(
            name=name,
            race=race,
            character_class=char_class,
            alignment=alignment,
            personality=personality,
        )


def _extract_value(line: str) -> str:
    line = line.strip()
    if line.startswith("**") and ":**" in line:
        parts = line.split(":**", 1)
        return parts[1].strip()
    parts = line.split(":", 1)
    return parts[1].strip() if len(parts) > 1 else ""
