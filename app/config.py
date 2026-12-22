import os
from pydantic_settings import BaseSettings, SettingsConfigDict


def _normalize_db_url(url: str) -> str:
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


class Settings(BaseSettings):
    database_url: str = _normalize_db_url(
        os.getenv("DATABASE_URL", "sqlite:///./cv_intel.db")
    )
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()