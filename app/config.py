from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Boop Marketplace"
    app_env: str = "local"
    database_url: str = "postgresql+asyncpg://boop:boop@localhost:5432/boop"
    redis_url: str = "redis://localhost:6379/0"
    llm_provider: str = "mock"
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    cors_origins: str = "http://localhost:8080"
    auto_create_tables: bool = False
    max_negotiation_rounds: int = Field(default=20, ge=1, le=200)

    @property
    def cors_origin_list(self) -> list[str]:
        return [value.strip() for value in self.cors_origins.split(",") if value.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
