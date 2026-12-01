"""Application settings loaded strictly through pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REBUILD_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed environment configuration matching .env.example."""

    model_config = SettingsConfigDict(
        env_file=str(REBUILD_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_version: str = "2.0.0"
    log_level: str = "INFO"
    cors_allow_origins: str = "http://localhost:5173"
    trust_proxy: bool = False

    llm_provider: str = ""
    gemini_api_key: str = ""
    llm_model: str = ""
    llm_fallback_models: str = ""
    llm_temperature: float = 0.2
    llm_max_output_tokens: int = 1024
    llm_timeout_seconds: int = 20
    openai_api_key: str = ""
    openai_base_url: str = ""

    embedding_provider: str = "local"
    embedding_model: str = "char-wb-tfidf-3-5"
    top_k: int = 5
    confidence_threshold: float = 0.22
    rrf_k: int = 60

    database_path: Path = Path("data/health_assistant.db")
    index_dir: Path = Path("data/processed")
    sources_dir: Path = Path("data/sources")
    config_dir: Path = Path("config")

    ask_rate_limit_per_min: int = 20
    default_rate_limit_per_min: int = 60
    answer_cache_size: int = 500
    answer_cache_ttl_seconds: int = 86400
    log_retention_days: int = 90

    tts_enabled: bool = True
    tts_max_chars: int = 800
    tts_gemini_model: str = ""
    tts_gemini_voice: str = "Kore"
    tts_timeout_seconds: int = 25
    admin_api_key: str = ""

    def resolve_path(self, rel_or_abs: Path) -> Path:
        """Resolve relative paths against the project root directory."""
        if rel_or_abs.is_absolute():
            return rel_or_abs
        return REBUILD_ROOT / rel_or_abs

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        if self.app_env == "production" or not self.cors_allow_origins.strip():
            return []
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]

    @property
    def llm_configured(self) -> bool:
        """Return True when an external LLM credential is configured for active mode."""
        provider = self.llm_provider.strip().lower()
        if provider == "mock":
            return False
        if provider == "openai":
            return bool(self.openai_api_key.strip())
        return bool(self.gemini_api_key.strip() or self.openai_api_key.strip())

    @property
    def llm_model_chain(self) -> list[str]:
        """Return ordered non-empty primary + fallback model names from configuration."""
        candidates = [self.llm_model, *self.llm_fallback_models.split(",")]
        seen: list[str] = []
        for item in candidates:
            cleaned = item.strip()
            if cleaned and cleaned not in seen:
                seen.append(cleaned)
        return seen


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
