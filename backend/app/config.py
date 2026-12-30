"""Environment configuration & database URL normalization for DerwiGo backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


def normalize_database_url(raw_url: str) -> str:
    """Normalize plain Postgres URLs to SQLAlchemy's psycopg v3 dialect.

    Neon, Railway, and Render commonly hand out ``postgres://`` or
    ``postgresql://`` URLs. Leaving them untouched makes SQLAlchemy try
    ``psycopg2``, which is not installed when using ``psycopg[binary]`` v3.
    Explicit driver URLs (e.g. ``postgresql+asyncpg://``) and SQLite URLs
    are returned unchanged.
    """
    cleaned = raw_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


class Settings(BaseSettings):
    """Application settings loaded from environment variables or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    database_url: str = ""
    test_database_url: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_seconds: float = 20.0
    demo_session_runs_limit: int = Field(default=5, ge=0)
    demo_daily_runs_limit: int = Field(default=40, ge=0)
    demo_cooldown_seconds: int = Field(default=10, ge=0)

    @property
    def normalized_database_url(self) -> str:
        return normalize_database_url(self.database_url)

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
