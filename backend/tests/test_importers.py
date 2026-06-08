from fastapi.testclient import TestClient
from app.importers import JsonImporter, YamlImporter, MarkdownImporter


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
