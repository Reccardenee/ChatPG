from app.config import BACKEND_DIR, Settings


def _settings(monkeypatch, tmp_path, database_url: str) -> Settings:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", database_url)
    return Settings()


def test_relative_sqlite_path_resolves_against_backend(monkeypatch, tmp_path):
    settings = _settings(monkeypatch, tmp_path, "sqlite:///./relative.db")
    expected = BACKEND_DIR / "relative.db"
    assert settings.database_url == f"sqlite:///{expected.as_posix()}"


def test_relative_sqlite_subdirectory_resolves_against_backend(monkeypatch, tmp_path):
    settings = _settings(monkeypatch, tmp_path, "sqlite:///data/chat.db")
    expected = BACKEND_DIR / "data" / "chat.db"
    assert settings.database_url == f"sqlite:///{expected.as_posix()}"


def test_driver_qualified_relative_sqlite_path_resolves_against_backend(monkeypatch, tmp_path):
    settings = _settings(monkeypatch, tmp_path, "sqlite+pysqlite:///./relative.db")
    expected = BACKEND_DIR / "relative.db"
    assert settings.database_url == f"sqlite+pysqlite:///{expected.as_posix()}"


def test_env_file_is_absolute_under_backend():
    assert Settings.model_config["env_file"] == BACKEND_DIR / ".env"


def test_default_relative_sqlite_path_resolves_against_backend(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    expected = BACKEND_DIR / "are.db"
    assert settings.database_url == f"sqlite:///{expected.as_posix()}"


def test_absolute_sqlite_path_is_unchanged(monkeypatch, tmp_path):
    absolute = (tmp_path / "absolute.db").resolve()
    url = f"sqlite:///{absolute.as_posix()}"
    assert _settings(monkeypatch, tmp_path, url).database_url == url


def test_posix_absolute_sqlite_path_is_unchanged(monkeypatch, tmp_path):
    url = "sqlite:////tmp/chatpg.db"
    assert _settings(monkeypatch, tmp_path, url).database_url == url


def test_memory_sqlite_url_is_unchanged(monkeypatch, tmp_path):
    assert _settings(monkeypatch, tmp_path, "sqlite://").database_url == "sqlite://"
    assert _settings(monkeypatch, tmp_path, "sqlite:///:memory:").database_url == "sqlite:///:memory:"


def test_sqlite_uri_url_is_unchanged(monkeypatch, tmp_path):
    url = "sqlite:///file:memdb1?mode=memory&cache=shared"
    assert _settings(monkeypatch, tmp_path, url).database_url == url


def test_query_bearing_sqlite_url_is_unchanged(monkeypatch, tmp_path):
    url = "sqlite:///./relative.db?check_same_thread=false"
    assert _settings(monkeypatch, tmp_path, url).database_url == url


def test_non_sqlite_url_is_unchanged(monkeypatch, tmp_path):
    url = "postgresql://user:secret@localhost/chatpg"
    assert _settings(monkeypatch, tmp_path, url).database_url == url
