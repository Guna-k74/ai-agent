from backend.core.config import PROJECT_ROOT, Settings


def test_relative_database_path_uses_project_root():
    settings = Settings(database_path="database/test.db")

    assert settings.database_path == PROJECT_ROOT / "database" / "test.db"
