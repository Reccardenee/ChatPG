from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.services.untrusted import sanitize_structured, sanitize_untrusted


@dataclass
class ImportResult:
    name: str
    race: str = ""
    character_class: str = ""
    alignment: str = ""
    personality: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    # Instruction-like input is flagged, not removed. The router logs these so
    # an import never fails just because a sheet contains hostile text.
    warnings: list[str] = field(default_factory=list)


class Importer(ABC):
    @staticmethod
    @abstractmethod
    def detect(content: str) -> bool:
        ...

    @staticmethod
    @abstractmethod
    def parse(content: str) -> ImportResult:
        ...


def sanitize_result(result: ImportResult) -> ImportResult:
    """Flag instruction-like content in every imported field."""
    findings: list[str] = []
    for field_name in ("name", "race", "character_class", "alignment"):
        value, hits = sanitize_untrusted(getattr(result, field_name))
        setattr(result, field_name, value)
        findings.extend(f"{field_name}:{hit}" for hit in hits)
    result.personality = sanitize_structured(
        result.personality, "personality", findings
    )
    result.warnings.extend(findings)
    return result


def result_from_mapping(data: dict) -> ImportResult:
    """Build an ImportResult from a JSON/YAML character mapping."""
    def text(key: str, *aliases: str) -> str:
        for k in (key, *aliases):
            value = data.get(k)
            if value not in (None, ""):
                return str(value).strip()
        return ""

    personality = data.get("personality", {})
    errors = []
    if isinstance(personality, list):
        personality = {"traits": [str(p) for p in personality]}
    elif isinstance(personality, str):
        personality = {"description": personality}
    elif not isinstance(personality, dict):
        errors.append("'personality' must be an object, a list or a string")
        personality = {}
    return sanitize_result(ImportResult(
        name=text("name"),
        race=text("race"),
        character_class=text("class", "character_class"),
        alignment=text("alignment"),
        personality=personality,
        errors=errors,
    ))
