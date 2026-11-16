import re

from app.importers.base import Importer, ImportResult, sanitize_result

# "Race: Elf", "**Race:** Elf", "**Race**: Elf", "- Race: Elf"
_FIELD_RE = re.compile(
    r"^[-*\s]*\**\s*(character\s+name|name|race|class|alignment)\s*\**\s*:\s*\**\s*(.+?)\s*$",
    re.IGNORECASE,
)
_TRAIT_RE = re.compile(r"^[-*]\s+\*\*(.+?):\*\*\s*(.+)$")
_HEADING_RE = re.compile(r'^#+\s+\w+', re.MULTILINE)
_LABEL_RE = re.compile(
    r"^[-*\s]*\**\s*(character\s+name|name|race|class|alignment)\s*\**\s*:",
    re.IGNORECASE,
)
_NAME_FIELDS = {"name", "character name"}


def _field_key(value: str) -> str:
    return " ".join(value.lower().split())


class MarkdownImporter(Importer):
    @staticmethod
    def has_heading(content: str) -> bool:
        return bool(_HEADING_RE.search(content))

    @staticmethod
    def detect(content: str) -> bool:
        if MarkdownImporter.has_heading(content):
            return True
        # Headingless sheets are still Markdown-style when they use field labels.
        return any(_FIELD_RE.match(line.strip()) for line in content.splitlines())

    @staticmethod
    def is_labeled_line(line: str) -> bool:
        """True when `line` starts with a character-sheet field label."""
        return bool(_LABEL_RE.match(line.strip()))

    @staticmethod
    def parse(content: str) -> ImportResult:
        heading = ""
        labeled_name = ""
        fields = {"race": "", "class": "", "alignment": ""}
        personality = {}

        for line in content.split("\n"):
            stripped = line.strip()
            if stripped.startswith("# ") and not heading:
                heading = stripped[2:].strip()
                continue
            trait = _TRAIT_RE.match(stripped)
            field = _FIELD_RE.match(stripped)
            if field:
                key = _field_key(field.group(1))
                value = field.group(2).strip()
                if key in _NAME_FIELDS:
                    labeled_name = value
                else:
                    fields[key] = value
            elif trait:
                personality[trait.group(1).strip()] = trait.group(2).strip()

        return sanitize_result(ImportResult(
            name=heading or labeled_name,
            race=fields["race"],
            character_class=fields["class"],
            alignment=fields["alignment"],
            personality=personality,
        ))
