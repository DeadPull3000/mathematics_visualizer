"""
Test fixtures and configuration for pytest.
"""

import os

# Before mde is imported: computations run on threads in the test process, so monkeypatching reaches them
# (tests/test_runtime.py tests the worker processes themselves), and the suite's many requests from one
# client are not rate limited (tests/test_middleware.py tests the limiter).
os.environ.setdefault("MDE_WORKERS", "0")
os.environ.setdefault("MDE_RATE_LIMIT_PER_MINUTE", "0")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from mde.app import app  # noqa: E402
from mde.config import settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def isolated_data_dir(tmp_path_factory):
    """Keep the exploration ledger written by tests out of the developer's real data directory."""
    original = settings.data_dir
    settings.data_dir = tmp_path_factory.mktemp("data")
    yield settings.data_dir
    settings.data_dir = original


@pytest.fixture(scope="session")
def client():
    """Shared FastAPI TestClient for HTTP endpoint testing."""
    with TestClient(app) as test_client:
        yield test_client
