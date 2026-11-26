"""Application configuration. All secrets come from environment variables."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "NEXUS"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://nexus:nexus@localhost:55433/nexus"
    redis_url: str = "redis://localhost:56380/0"

    # "celery" (production), "thread" (single-process dev), "sync" (tests)
    task_mode: str = "thread"

    jwt_secret: str = Field(default="dev-only-insecure-secret-change-me-0000", min_length=32)
    jwt_ttl_minutes: int = 60 * 12
    cookie_secure: bool = False

    demo_mode: bool = True
    storage_dir: Path = Path("./data/uploads")
    model_cache_dir: Path = Path.home() / ".cache" / "nexus-models"
    max_upload_mb: int = 25

    # Defaults for newly created workspaces (tests use the deterministic hash embedder).
    default_embedding_provider: str = "local"
    default_embedding_model: str = "BAAI/bge-small-en-v1.5"
    default_rerank_provider: str = "local"

    openai_api_key: str = ""
    cohere_api_key: str = ""

    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "nexus-api"
    log_level: str = "INFO"

    # URL ingestion SSRF guard: set true only for local testing.
    allow_private_urls: bool = False

    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
