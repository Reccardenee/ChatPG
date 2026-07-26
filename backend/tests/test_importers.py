from unittest.mock import patch

from fastapi.testclient import TestClient
from app.importers import JsonImporter, YamlImporter, MarkdownImporter, PdfImporter


def test_json_import():
    content = '{"name": "Aric", "race": "Human", "class": "Fighter"}'
    assert JsonImporter.detect(content)
    result = JsonImporter.parse(content)
    assert result.name == "Aric"
    assert result.race == "Human"
    assert result.character_class == "Fighter"


def test_json_import_detect_false():
    assert not JsonImporter.detect("not json")


def test_yaml_import():
    content = "name: Aric\nrace: Human\nclass: Fighter\n"
    assert YamlImporter.detect(content)
    result = YamlImporter.parse(content)
    assert result.name == "Aric"
    assert result.race == "Human"
    assert result.character_class == "Fighter"


def test_markdown_import():
    content = "# Captain Aric\n**Race:** Human\n**Class:** Fighter\n**Alignment:** Lawful Good"
    assert MarkdownImporter.detect(content)
    result = MarkdownImporter.parse(content)
    assert result.name == "Captain Aric"
    assert result.race == "Human"


def test_import_endpoint(client: TestClient):
    content = b'{"name": "Aric", "race": "Human", "class": "Fighter"}'
    response = client.post(
        "/characters/import",
        files={"file": ("aric.json", content, "application/json")},
    )
    assert response.status_code == 201
    assert response.json()["name"] == "Aric"


def test_pdf_import_extracts_character_fields():
    class Page:
        def extract_text(self):
            return "# Elowen\nRace: Elf\nClass: Ranger\nAlignment: Neutral Good"

    class Reader:
        pages = [Page()]

    with patch("app.importers.pdf_importer.PdfReader", return_value=Reader()):
        result = PdfImporter.parse_bytes(b"%PDF-test")

    assert result.errors == []
    assert result.name == "Elowen"
    assert result.race == "Elf"
    assert result.character_class == "Ranger"
