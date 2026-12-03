"""Application configuration for ainews."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderChoice = Literal["auto", "nvidia", "gemini", "openai", "anthropic", "deterministic"]


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Storage & localization
    ainews_db_path: Path = Field(default=Path("./data/ainews.db"))
    editions_dir: Path = Field(default=Path("./data/editions"))
    timezone: str = Field(default="Asia/Kolkata")

    # LLM Provider & credentials
    llm_provider: ProviderChoice = Field(default="auto")
    nvidia_api_key: str = Field(default="")
    nvidia_base_url: str = Field(default="https://integrate.api.nvidia.com/v1")
    nvidia_model: str = Field(default="nvidia/nemotron-3.5-lightning-30b-a3b")

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")

    openai_api_key: str = Field(default="")
    openai_model: str = Field(default="gpt-4o-mini")

    anthropic_api_key: str = Field(default="")
    anthropic_model: str = Field(default="claude-3-5-haiku-latest")

    # Operational budgets & limits
    max_llm_requests_per_refresh: int = Field(default=50, ge=1)
    max_content_chars: int = Field(default=12000, ge=500)
    llm_concurrency: int = Field(default=3, ge=1, le=10)
    llm_retry_limit: int = Field(default=1, ge=0, le=5)
    llm_timeout_seconds: int = Field(default=90, ge=5)

    # Ingestion limits
    max_articles_per_source: int = Field(default=15, ge=1, le=50)
    max_arxiv_papers: int = Field(default=25, ge=1, le=100)
    max_github_repos: int = Field(default=10, ge=1, le=30)
    fetch_timeout_seconds: int = Field(default=20, ge=5, le=120)
    extract_full_text: bool = Field(default=True)

    # Optional scheduler
    auto_refresh_cron_hour: int | None = Field(default=None, ge=0, le=23)

    @field_validator("auto_refresh_cron_hour", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @property
    def tz(self) -> ZoneInfo:
        """Return configured ZoneInfo, defaulting safely to Asia/Kolkata."""
        try:
            return ZoneInfo(self.timezone)
        except Exception:
            return ZoneInfo("Asia/Kolkata")

    def resolve_active_provider(self) -> tuple[str, str]:
        """Return (provider_name, model_name) based on config and present API keys."""
        choice = self.llm_provider
        if choice == "deterministic":
            return ("deterministic", "heuristic-v1")

        providers = {
            "nvidia": (self.nvidia_api_key, self.nvidia_model),
            "gemini": (self.gemini_api_key, self.gemini_model),
            "openai": (self.openai_api_key, self.openai_model),
            "anthropic": (self.anthropic_api_key, self.anthropic_model),
        }

        if choice != "auto":
            key, model = providers[choice]
            if key.strip():
                return (choice, model)
            return ("deterministic", "heuristic-v1")

        for name in ("nvidia", "gemini", "openai", "anthropic"):
            key, model = providers[name]
            if key.strip():
                return (name, model)
        return ("deterministic", "heuristic-v1")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached Settings instance."""
    return Settings()
