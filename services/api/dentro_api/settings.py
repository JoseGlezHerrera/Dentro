"""Everything that changes between machines. Read from DENTRO_* variables, never from the repo."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

MIB = 1024 * 1024


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DENTRO_")

    database_url: str
    secret: SecretStr = Field(min_length=32)  # signs links and hides every key kept in the database
    worker_token: SecretStr = Field(min_length=32)

    s3_endpoint: str
    s3_bucket: str
    s3_key: SecretStr
    s3_secret: SecretStr
    s3_region: str = "auto"

    static: Path | None = None  # the built pages, when no CDN serves them

    # The closed beta: what one graphics card and a free storage plan can take.
    places_per_day: int = 6
    storage_bytes: int = 8_000_000_000
    video_bytes: int = 1_500_000_000

    part_bytes: int = 16 * MIB
    upload_url_seconds: int = 2 * 3600
    view_url_seconds: int = 600  # how long a visit already open survives its link
    lease_seconds: int = 120
    attempts: int = 3


@lru_cache
def get_settings() -> Settings:
    return Settings()  # the values come from the environment
