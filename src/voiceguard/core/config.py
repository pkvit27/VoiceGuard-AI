from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_DEFAULT_JWT_SECRET = "voiceguard-dev-only-secret-change-in-production-32bytes"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "VoiceGuard AI"
    API_V1_PREFIX: str = "/api/v1"

    JWT_SECRET_KEY: str = _DEV_DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    DATABASE_URL: str = "postgresql+psycopg2://voiceguard:voiceguard@localhost:5432/voiceguard"

    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    CELERY_TASK_ALWAYS_EAGER: bool = False
    MAX_QUEUE_DEPTH: int = 5000
    CELERY_MAX_RETRIES: int = 3

    # LLM settings: demo mode works deterministically with no API key
    LLM_MODE: str = "demo"  # "demo" | "openai" | "anthropic" | "disabled"
    LLM_PROVIDER: str = "demo"
    LLM_MODEL: str = "voiceguard-contextual-demo-v1"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_TIMEOUT_SECONDS: float = 8.0
    LLM_PROMPT_VERSION: str = "v1.0.0"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def validate_security_invariants(self) -> None:
        if self.APP_ENV.lower() == "production":
            if self.JWT_SECRET_KEY == _DEV_DEFAULT_JWT_SECRET or len(self.JWT_SECRET_KEY) < 32:
                raise RuntimeError(
                    "SECURITY_INVARIANT_VIOLATION: JWT_SECRET_KEY must be overridden with >=32 chars in production."
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()
