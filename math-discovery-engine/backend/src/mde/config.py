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

    # Browser origins allowed to call the API: a comma-separated list or a JSON array
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_CORS_ORIGINS)
    )

    # Where the SQLite exploration ledger lives. A relative path is resolved against the working directory.
    data_dir: Path = Path("data")

    # Mathematical engine limits
    planarity_edge_limit: int = Field(default=1000, ge=0)
    algebraic_solve_timeout_sec: float = Field(default=5.0, gt=0, le=60)

    # BLAS and OpenMP threads per process. More threads rarely help matrices this small, and the default
    # (one per CPU, in each of NumPy's and SciPy's pools) can be a hundred times slower: see mathcore.threads.
    blas_threads: int = Field(default=1, ge=1, le=64)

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
