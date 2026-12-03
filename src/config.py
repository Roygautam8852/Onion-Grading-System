"""Application configuration loaded from environment variables.

Default configuration targets a local SQLite database and local disk storage
under ``data/storage/``. Setting ``DATABASE_URL`` switches cleanly to
PostgreSQL (or any other SQLAlchemy-supported database).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the repository root directory: <repo>/src/config.py -> <repo>
BASE_DIR: Path = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE_PATH: Path = BASE_DIR / "data" / "onion_grade.db"
DEFAULT_STORAGE_DIR: Path = BASE_DIR / "data" / "storage"


class Settings(BaseSettings):
    """Central configuration for the OnionGrade AI backend."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="OnionGrade AI", alias="APP_NAME")
    database_url: str = Field(
        default=f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}",
        alias="DATABASE_URL",
    )
    sql_echo: bool = Field(default=False, alias="SQL_ECHO")
    storage_dir: Path = Field(default=DEFAULT_STORAGE_DIR, alias="STORAGE_DIR")
    media_url_prefix: str = Field(default="/media", alias="MEDIA_URL_PREFIX")
    max_upload_size_bytes: int = Field(
        default=20 * 1024 * 1024,  # 20 MB
        alias="MAX_UPLOAD_SIZE_BYTES",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance (call ``get_settings.cache_clear()`` if env changes)."""
    return Settings()
