"""Deployment settings come from MDE_* environment variables (plan task 1.2)."""

import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from mde.config import DEFAULT_CORS_ORIGINS, Settings


def load(monkeypatch, **env: str) -> Settings:
    """Build settings from exactly these variables, ignoring the shell and any .env file."""
    for name in [key for key in os.environ if key.upper().startswith("MDE_")]:
        monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)


def test_defaults(monkeypatch):
    settings = load(monkeypatch)
    assert (settings.host, settings.port, settings.reload, settings.log_level) == ("127.0.0.1", 8000, False, "INFO")
    assert settings.cors_origins == DEFAULT_CORS_ORIGINS
    assert settings.data_dir == Path("data")
    assert settings.blas_threads == 1


def test_cors_origins_accept_a_comma_separated_list(monkeypatch):
    settings = load(monkeypatch, MDE_CORS_ORIGINS=" https://a.example , https://b.example ,")
    assert settings.cors_origins == ["https://a.example", "https://b.example"]


def test_cors_origins_accept_a_json_array(monkeypatch):
    settings = load(monkeypatch, MDE_CORS_ORIGINS='["https://a.example"]')
    assert settings.cors_origins == ["https://a.example"]


def test_values_are_read_from_the_environment(monkeypatch, tmp_path):
    settings = load(
        monkeypatch,
        MDE_HOST="0.0.0.0",
        MDE_PORT="9000",
        MDE_LOG_LEVEL="debug",
        MDE_DATA_DIR=str(tmp_path),
        MDE_ALGEBRAIC_SOLVE_TIMEOUT_SEC="2.5",
        MDE_BLAS_THREADS="4",
    )
    assert (settings.host, settings.port, settings.log_level) == ("0.0.0.0", 9000, "DEBUG")
    assert settings.data_dir == tmp_path
    assert settings.algebraic_solve_timeout_sec == 2.5
    assert settings.blas_threads == 4


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MDE_PORT", "0"),
        ("MDE_PORT", "http"),
        ("MDE_LOG_LEVEL", "LOUD"),
        ("MDE_ALGEBRAIC_SOLVE_TIMEOUT_SEC", "0"),
        ("MDE_PLANARITY_EDGE_LIMIT", "-1"),
        ("MDE_BLAS_THREADS", "0"),
    ],
)
def test_invalid_values_are_rejected_at_startup(monkeypatch, name, value):
    with pytest.raises(ValidationError):
        load(monkeypatch, **{name: value})


def test_cors_allows_configured_origins_only(client):
    preflight = {"Access-Control-Request-Method": "POST"}
    allowed = client.options("/api/process-object", headers={"Origin": "http://localhost:3000", **preflight})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-credentials" not in allowed.headers

    refused = client.options("/api/process-object", headers={"Origin": "https://evil.example", **preflight})
    assert refused.status_code == 400
    assert "access-control-allow-origin" not in refused.headers


def test_the_app_caps_blas_threads(client):
    """The app limits NumPy's and SciPy's thread pools when it starts (mathcore.threads)."""
    from mathcore.threads import thread_pools
    from mde.config import settings

    pools = thread_pools()
    assert any(pool["api"] == "blas" for pool in pools)
    assert all(pool["threads"] <= settings.blas_threads for pool in pools)
