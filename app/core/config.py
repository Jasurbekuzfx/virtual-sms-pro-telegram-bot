"""Application configuration.

All secrets (bot token, provider API keys, encryption key, JWT secret) come from the
environment or a local ``.env`` file that is never committed. Nothing secret is stored
in the database.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class ProviderMode(StrEnum):
    """``mock`` uses the in-process mock provider only; ``live`` uses real provider APIs."""

    MOCK = "mock"
    LIVE = "live"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"

    # --- Infrastructure -------------------------------------------------------------
    database_url: str = Field(
        default="postgresql+asyncpg://vsms:vsms@localhost:5432/vsms",
        description="SQLAlchemy async URL (postgresql+asyncpg://...)",
    )
    database_pool_size: int = 10
    database_max_overflow: int = 10
    redis_url: str = "redis://localhost:6379/0"

    # --- Telegram -------------------------------------------------------------------
    bot_token: SecretStr | None = None
    bot_webhook_url: str | None = None
    bot_webhook_secret: SecretStr | None = None
    # Comma-separated Telegram IDs that are bootstrapped as owners on first start.
    owner_telegram_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)

    # --- Providers ------------------------------------------------------------------
    provider_mode: ProviderMode = ProviderMode.MOCK
    fivesim_api_key: SecretStr | None = None
    fivesim_base_url: str = "https://5sim.net/v1"
    onlinesim_api_key: SecretStr | None = None
    onlinesim_base_url: str = "https://onlinesim.io/api"
    provider_http_timeout: float = 20.0

    # --- Money ----------------------------------------------------------------------
    wallet_currency: str = "UZS"

    # --- Security -------------------------------------------------------------------
    # Fernet key (urlsafe base64, 32 bytes) used to encrypt SMS content at rest.
    encryption_key: SecretStr | None = None
    # HMAC secret for signing Telegram callback data.
    callback_secret: SecretStr | None = None
    jwt_secret: SecretStr | None = None
    jwt_ttl_minutes: int = 60
    admin_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    @field_validator("owner_telegram_ids", "admin_allowed_origins", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, int):
            return [value]
        return value

    @field_validator("wallet_currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        value = value.strip().upper()
        if len(value) != 3 or not value.isalpha():
            raise ValueError("wallet_currency must be a 3-letter ISO 4217 code")
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env is Environment.PRODUCTION

    def require_production_secrets(self) -> None:
        """Fail fast at startup in production if a required secret is missing."""
        if not self.is_production:
            return
        missing = [
            name
            for name in ("bot_token", "encryption_key", "callback_secret", "jwt_secret")
            if getattr(self, name) is None
        ]
        if self.provider_mode is ProviderMode.LIVE and not (
            self.fivesim_api_key or self.onlinesim_api_key
        ):
            missing.append("fivesim_api_key or onlinesim_api_key")
        if missing:
            raise RuntimeError(f"Missing required production settings: {', '.join(missing)}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
