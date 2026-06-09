"""Application settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Anthropic ---
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(default="claude-sonnet-4-5", alias="ANTHROPIC_MODEL")
    mock_mode: bool = Field(default=False, alias="MOCK_MODE")

    # --- DB ---
    database_url: str = Field(
        default="postgresql+asyncpg://timper:timper@localhost:5432/civicpulse",
        alias="DATABASE_URL",
    )

    # --- Source endpoints ---
    brussels_council_base_url: str = Field(
        default="https://publi.bruxelles.be/conseil-communal",
        alias="BRUSSELS_COUNCIL_BASE_URL",
    )
    public_inquiry_base_url: str = Field(
        default="https://openpermits.brussels",
        alias="PUBLIC_INQUIRY_BASE_URL",
    )
    press_rss_le_soir: str = Field(default="", alias="PRESS_RSS_LE_SOIR")
    press_rss_bruzz: str = Field(default="", alias="PRESS_RSS_BRUZZ")
    press_rss_bx1: str = Field(default="", alias="PRESS_RSS_BX1")
    press_rss_la_capitale: str = Field(default="", alias="PRESS_RSS_LA_CAPITALE")

    # --- Social ---
    x_bearer_token: str = Field(default="", alias="X_BEARER_TOKEN")
    facebook_page_token: str = Field(default="", alias="FACEBOOK_PAGE_TOKEN")

    # --- Scan orchestrator ---
    adapter_timeout_seconds: float = Field(default=20.0, alias="ADAPTER_TIMEOUT_SECONDS")
    nlp_concurrency: int = Field(default=8, alias="NLP_CONCURRENCY")

    # --- App ---
    app_env: Literal["local", "staging", "production"] = Field(default="local", alias="APP_ENV")
    log_level: Literal["debug", "info", "warning", "error"] = Field(
        default="info", alias="LOG_LEVEL"
    )
    cors_origins: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
