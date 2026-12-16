"""Application configuration loaded securely from environment variables."""

from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str = ""

    app_env: str = "development"
    app_name: str = "School Timetable Management System"
    log_level: str = "INFO"
    solver_max_time_seconds: int = 60
    default_timezone: str = "UTC"

    @field_validator("supabase_url")
    @classmethod
    def normalize_supabase_url(cls, value: str) -> str:
        url = value.strip().rstrip("/")
        if url.endswith("/rest/v1"):
            url = url[: -len("/rest/v1")]
        if not url.startswith("https://") and not url.startswith("http://"):
            raise ValueError("SUPABASE_URL must start with http:// or https://")
        return url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
