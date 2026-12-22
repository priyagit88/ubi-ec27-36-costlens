"""Application settings, read from environment variables (12-factor config).

Nothing secret is hard-coded: defaults here are only safe local placeholders.
Real values come from the .env file (never committed) or container environment.
"""

from functools import lru_cache

from pydantic import model_validator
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
    # "production" refuses to start with a placeholder secret; "development" only warns (see main.py).
    app_env: str = "development"

    # Login throttling (app/services/throttle.py): this many wrong passwords in the window locks that
    # email + address pair out for the rest of the window.
    login_max_failures: int = 5
    login_window_seconds: int = 60
    # Optimisation Agent limits (ai/agent.py): a run stops at whichever comes first.
    agent_timeout_seconds: float = 150.0
    agent_max_tool_calls: int = 8
    # Where the web app is reached; used in links inside notification previews (FR-S02).
    app_public_url: str = "http://localhost:8080"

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
    def secret_is_placeholder(self) -> bool:
        secret = self.jwt_secret.lower()
        return len(secret) < 32 or secret.startswith(("change-me", "local-dev-secret", "changeme"))

    @model_validator(mode="after")
    def _no_placeholder_secret_in_production(self) -> "Settings":
        if self.app_env.lower() == "production" and self.secret_is_placeholder:
            raise ValueError("JWT_SECRET is a placeholder or too short: set a random value of 32+ characters "
                             "before running with APP_ENV=production")
        return self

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
