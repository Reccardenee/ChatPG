from dataclasses import dataclass, field


@dataclass
class ImportResult:
    name: str
    race: str = ""
    character_class: str = ""
    alignment: str = ""
    personality: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


class Importer:
    @staticmethod
    def detect(content: str) -> bool:
        raise NotImplementedError

    @staticmethod
    def parse(content: str) -> ImportResult:
        raise NotImplementedError
