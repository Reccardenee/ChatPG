from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import SPAStaticFiles


def _make_client(tmp_path) -> TestClient:
    (tmp_path / "index.html").write_text("<html>app shell</html>", encoding="utf-8")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "app.js").write_text("console.log('app')", encoding="utf-8")
    app = FastAPI()
    app.mount("/", SPAStaticFiles(directory=tmp_path, html=True), name="frontend")
    return TestClient(app)


def test_serves_index_at_root(tmp_path):
    response = _make_client(tmp_path).get("/")
    assert response.status_code == 200
    assert "app shell" in response.text


def test_serves_static_asset(tmp_path):
    response = _make_client(tmp_path).get("/assets/app.js")
    assert response.status_code == 200
    assert "console.log" in response.text


def test_client_route_falls_back_to_index(tmp_path):
    response = _make_client(tmp_path).get("/characters")
    assert response.status_code == 200
    assert "app shell" in response.text


def test_missing_asset_is_not_replaced_by_index(tmp_path):
    response = _make_client(tmp_path).get("/assets/missing.js")
    assert response.status_code == 404


def test_reserved_backend_prefix_is_not_replaced_by_index(tmp_path):
    response = _make_client(tmp_path).get("/api/missing")
    assert response.status_code == 404
