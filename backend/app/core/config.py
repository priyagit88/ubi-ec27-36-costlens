"""Application settings, read from environment variables (12-factor config).

Nothing secret is hard-coded: defaults here are only safe local placeholders.
Real values come from the .env file (never committed) or container environment.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_user: str = "costlens"
    postgres_password: str = "change-me"
    postgres_db: str = "costlens"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Login tokens (app/auth.py). The default secret is only for tests/local runs; .env sets a real one.
    jwt_secret: str = "local-dev-secret-change-me-in-env-0123456789"
    jwt_expire_minutes: int = 60

    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173"

    # Demo data (app/seed.py). Off unless enabled; the password is never hard-coded.
    seed_demo_data: bool = False
    demo_user_password: str = ""

    # Local language models served by Ollama (ai/llm.py, decisions.md D-052). No API key needed.
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:1.7b"           # picked by a measured test on an 8 GB laptop (D-052)
    embed_model: str = "nomic-embed-text"
    llm_timeout_seconds: float = 120.0      # one model call; CPU-only laptops are slow, so be generous
    llm_think: bool = False                 # Qwen3 "thinking" mode off: twice as slow, no better tool use

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Settings are read once and reused (cached)."""
    return Settings()
