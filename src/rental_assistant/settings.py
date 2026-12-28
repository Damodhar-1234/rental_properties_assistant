"""All runtime configuration, read from the environment (or .env in development)."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["development", "production"] = "development"
    log_level: str = "INFO"

    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    redis_max_connections: int = 100

    # Production verifies tokens from your identity provider (Firebase, Auth0, Cognito, ...).
    jwt_jwks_url: str | None = None
    jwt_issuer: str | None = None
    jwt_audience: str | None = None
    # Development and load tests only: a shared HS256 secret.
    jwt_dev_secret: SecretStr | None = None

    cache_ttl_seconds: int = 6 * 3600
    """How long a finished answer is reused for the same question."""
    record_ttl_seconds: int = 24 * 3600
    """How long a client can still fetch a search by id."""

    job_timeout_seconds: int = 300
    job_max_tries: int = 2
    queue_timeout_seconds: int = 1800
    max_queue_depth: int = 2000
    worker_concurrency: int = 10

    searches_per_minute: int = 20
    """Per user, cached or not."""
    fresh_searches_per_day: int = 30
    """Per user, counting only searches that start a paid agent run."""
    poll_interval_seconds: int = 5

    research_backend: Literal["crew", "stub"] = "crew"
    """`stub` returns canned data after a delay, so load tests cost nothing."""
    stub_delay_seconds: float = 5.0
    openai_model: str = "gpt-4o"
    openai_api_key: SecretStr | None = None

    @property
    def running_stale_seconds(self) -> int:
        # If a worker dies, arq re-runs the job once its lock expires, just after job_timeout.
        return 2 * self.job_timeout_seconds + 60

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.record_ttl_seconds < self.cache_ttl_seconds:
            raise ValueError("RECORD_TTL_SECONDS must be at least CACHE_TTL_SECONDS")
        if self.environment == "production":
            if not (self.jwt_jwks_url and self.jwt_issuer and self.jwt_audience):
                raise ValueError("production requires JWT_JWKS_URL, JWT_ISSUER and JWT_AUDIENCE")
            if self.jwt_dev_secret:
                raise ValueError("JWT_DEV_SECRET must not be set in production")
            if self.research_backend == "stub":
                raise ValueError("RESEARCH_BACKEND=stub is not allowed in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
