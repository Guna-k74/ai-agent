from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    itachi_host: str = "127.0.0.1"
    itachi_port: int = 8000
    itachi_api_key: str = ""
    database_path: Path = PROJECT_ROOT / "database" / "itachi.db"
    ai_api_base: str = "https://api.openai.com/v1"
    ai_api_key: str = ""
    ai_external_data_consent: bool = False
    ai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = 60

    @field_validator("database_path", mode="before")
    @classmethod
    def resolve_database_path(cls, value: object) -> Path:
        path = Path(value)
        if not path.is_absolute():
            return PROJECT_ROOT / path
        return path


settings = Settings()
