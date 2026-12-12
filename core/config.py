from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5433/agentslab"
    )
    llm_provider: str = Field(default="gemini")
    llm_api_key: str = Field(default="")
    llm_model: str = Field(default="gemini-3.1-flash-lite")
    llm_max_tokens: int = Field(default=8192, ge=1)
    llm_retry_attempts: int = Field(default=3, ge=1)
    llm_retry_delay_seconds: float = Field(default=2.0, ge=0.0)
    max_review_rounds: int = Field(default=2, ge=1)
    max_supervisor_steps: int = Field(default=8, ge=1)
    max_llm_calls_per_run: int = Field(default=20, ge=1)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
