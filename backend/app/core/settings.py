"""One validated settings object, read once at startup."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "staging", "production"] = "development"
    database_url: str
    private_upload_dir: str = "/var/lib/sentinelmesh/uploads"
    max_upload_bytes: int = Field(5_242_880, gt=0, le=100_000_000)
    correlation_window_minutes: int = Field(15, gt=0, le=1440)
    model_enabled: bool = False
    ollama_base_url: str = "http://ollama:11434"
    ollama_model: str = ""
    model_timeout_seconds: float = Field(45, gt=0, le=600)
    max_job_attempts: int = Field(3, gt=0, le=20)
    job_lease_seconds: int = Field(120, gt=5)
    log_level: str = "INFO"
    session_secret: str = ""
    allowed_origins: list[str] = ["http://localhost:3000"]
    seed_demo_users: bool = False
    max_active_runs_per_user: int = Field(3, gt=0)
    evaluation_dataset: str = ""
    # Plugins and connectors
    extra_plugins: list[str] = ["app.plugins.contrib.firewall:FirewallPlugin"]
    watch_root: str = "/var/lib/sentinelmesh/inbox"
    connector_poll_seconds: int = Field(15, ge=2, le=3600)
    connector_settle_seconds: float = Field(5, ge=0, le=600)

    @model_validator(mode="after")
    def check_safety(self) -> Settings:
        if self.model_enabled and not self.ollama_model:
            raise ValueError("OLLAMA_MODEL is required when MODEL_ENABLED=true.")
        if self.app_env == "production":
            if len(self.session_secret) < 32:
                raise ValueError("SESSION_SECRET must be at least 32 characters in production.")
            if self.seed_demo_users:
                raise ValueError("SEED_DEMO_USERS must be false in production.")
            if any("localhost" in o for o in self.allowed_origins):
                raise ValueError("ALLOWED_ORIGINS must not include localhost in production.")
        if self.app_env == "test" and not self.database_url.rsplit("/", 1)[-1].endswith("_test"):
            raise ValueError("Tests must use a database whose name ends in _test.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
