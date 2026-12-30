from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VALID_THINKING_LEVELS = {"minimal", "low", "medium", "high", "xhigh"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_env: str = "development"
    log_level: str = "INFO"

    # PostgreSQL
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432

    # S3-Compatible Object Storage (Backblaze B2 / AWS S3)
    s3_endpoint_url: str | None = None
    s3_region: str
    s3_bucket_name: str
    s3_access_key_id: str
    s3_secret_access_key: str
    s3_presigned_url_expiry: int = Field(default=900, ge=60, le=3600)

    # Gemini
    gemini_api_key: str
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_thinking_level: str | None = None
    gemini_request_timeout_sec: float = Field(default=45.0, gt=0.0, le=300.0)
    gemini_http_retry_attempts: int = Field(default=1, ge=0, le=5)

    @field_validator("s3_endpoint_url")
    @classmethod
    def validate_endpoint_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith("https://"):
            raise ValueError("S3_ENDPOINT_URL must start with https://")
        return cleaned

    @field_validator("s3_bucket_name")
    @classmethod
    def validate_bucket_name(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned != cleaned.lower():
            raise ValueError("S3_BUCKET_NAME must be all lowercase")
        return cleaned

    @field_validator("gemini_thinking_level")
    @classmethod
    def validate_thinking_level(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip().lower()
        if cleaned not in VALID_THINKING_LEVELS:
            allowed = ", ".join(sorted(VALID_THINKING_LEVELS))
            raise ValueError(f"GEMINI_THINKING_LEVEL must be one of: {allowed}")
        return cleaned

    @property
    def database_url(self) -> str:
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        return (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()