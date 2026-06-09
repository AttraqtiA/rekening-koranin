from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Rekening Koranin"
    app_env: str = "development"
    database_url: str = "sqlite:///./storage/dev.db"
    redis_url: str = "redis://localhost:6379/0"
    storage_root: Path = Path("storage")
    stage1_model_path: Path = Path("models/stage1_table_detector.pt")
    stage2_model_path: Path = Path("models/stage2_structure_detector.pt")
    ocr_backend: str = "paddle"
    max_upload_mb: int = Field(default=30, ge=1, le=200)
    job_retention_hours: int = Field(default=24, ge=1)
    cors_origins: str = "http://localhost:3000"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
