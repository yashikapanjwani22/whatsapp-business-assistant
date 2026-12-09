"""Application settings, validated once at start-up.

Values come from environment variables (prefix ``PREPWISE_``) or a local, git-ignored
``.env`` file. Secrets are typed as ``SecretStr`` so they never appear in logs or reprs.
Only settings needed by the current stage are required; later services are optional
until the stage that uses them.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    CI = "ci"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """All runtime configuration for Prepwise."""

    model_config = SettingsConfigDict(
        env_prefix="PREPWISE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,  # a blank line in .env means "not set"
    )

    environment: Environment = Environment.LOCAL
    timezone: str = "Asia/Kolkata"
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARNING|ERROR)$")
    dry_run: bool = False

    # Services (filled in at Stage 5; optional until then).
    database_url: SecretStr | None = None
    google_service_account_json: SecretStr | None = None
    brevo_api_key: SecretStr | None = None
    brevo_sender_email: str | None = None
    admin_email: str | None = None
    # Base URL of the owner view; the secret link is <app_url>/?b=<token>.
    app_url: str = "http://localhost:8501"
    # Admin sign-in (Supabase Auth). The anon key is a public, API-level key; it is kept
    # out of the repo anyway. Without these, the admin page refuses to open.
    supabase_url: str | None = None
    supabase_anon_key: SecretStr | None = None

    # Seconds for every external call; retries use exponential backoff on top.
    http_timeout_s: float = Field(default=20.0, gt=0, le=120)
    max_retries: int = Field(default=5, ge=0, le=10)

    @field_validator("timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown timezone: {value!r}") from exc
        return value

    def require_database(self) -> SecretStr:
        """Return the database URL, or fail with a clear message if it is missing."""
        if self.database_url is None:
            raise RuntimeError("PREPWISE_DATABASE_URL is not set; see .env.example")
        return self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load settings once per process."""
    return Settings()
