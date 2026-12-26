"""
Application settings
====================
Every deployment setting comes from an environment variable with the prefix
``MDE_`` (for example ``MDE_CORS_ORIGINS``) or from a ``.env`` file in the
working directory. ``backend/.env.example`` lists them all.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PROJECT_NAME = "Visual Mathematical Discovery Engine"
DESCRIPTION = (
    "Multi-domain mathematical engine providing exact symbolic computation, "
    "spectral topology, persistent homology, and conjecture discovery."
)

LogLevel = Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"]

DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
    "http://127.0.0.1:8000",
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MDE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server (used by `python -m mde`; uvicorn's own flags take precedence when it is run directly)
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    reload: bool = False
    log_level: LogLevel = "INFO"
    log_format: Literal["text", "json"] = "text"
    # Prometheus counters at GET /metrics, and OpenTelemetry traces (needs the otel extra).
    metrics: bool = True
    otel_endpoint: str | None = Field(default=None, description="OTLP/HTTP traces URL; unset: no tracing")

    # Domains from other installed packages (entry points in the group "mde.domains"). They run with the
    # server's rights, so install only packages you trust; false ignores them all.
    plugins: bool = True

    # Browser origins allowed to call the API: a comma-separated list or a JSON array
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_CORS_ORIGINS)
    )

    # Where the SQLite exploration ledger lives. A relative path is resolved against the working directory.
    data_dir: Path = Path("data")
    # Sessions per workspace, and explorations per session.
    max_sessions: int = Field(default=200, ge=1)
    max_explorations: int = Field(default=500, ge=1)

    # Mathematical engine limits
    planarity_edge_limit: int = Field(default=1000, ge=0)
    algebraic_solve_timeout_sec: float = Field(default=5.0, gt=0, le=60)

    # BLAS and OpenMP threads per process. More threads rarely help matrices this small, and the default
    # (one per CPU, in each of NumPy's and SciPy's pools) can be a hundred times slower: see mathcore.threads.
    blas_threads: int = Field(default=1, ge=1, le=64)

    # Execution runtime (mde.runtime). Computations run in this many worker processes; 0 runs them on threads
    # in the server process instead (no isolation and no hard time limit: for tests and debugging).
    workers: int = Field(default=2, ge=0, le=64)
    # Requests that find every worker busy wait in a line this long; beyond it they get HTTP 503.
    max_queue: int = Field(default=32, ge=0, le=10_000)
    # A synchronous computation running longer is stopped (HTTP 504); jobs get the longer limit.
    request_timeout_sec: float = Field(default=15.0, gt=0, le=600)
    job_timeout_sec: float = Field(default=120.0, gt=0, le=3600)
    # Jobs not yet finished, and finished jobs kept for collection (oldest dropped first, and after job_ttl_sec).
    max_active_jobs: int = Field(default=32, ge=1, le=10_000)
    max_retained_jobs: int = Field(default=256, ge=1, le=100_000)
    job_ttl_sec: float = Field(default=3600.0, gt=0)
    # Seconds between keep-alive comments on Server-Sent Event streams.
    sse_heartbeat_sec: float = Field(default=15.0, gt=0, le=300)

    # Result cache: total bytes, largest single result, and lifetime of an entry.
    cache_max_bytes: int = Field(default=256 * 1024 * 1024, ge=0)
    cache_max_entry_bytes: int = Field(default=8 * 1024 * 1024, ge=0)
    cache_max_entries: int = Field(default=4096, ge=1)
    cache_ttl_sec: int = Field(default=3600, ge=1)

    # Request limits: largest accepted body, and a per-client token bucket (requests per minute, burst size).
    # A rate of 0 turns rate limiting off.
    max_body_bytes: int = Field(default=4 * 1024 * 1024, ge=1024)
    rate_limit_per_minute: float = Field(default=240.0, ge=0)
    rate_limit_burst: int = Field(default=60, ge=1)

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalise_log_level(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: Any) -> Any:
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                return json.loads(text)
            return [origin.strip() for origin in text.split(",") if origin.strip()]
        return value


settings = Settings()
