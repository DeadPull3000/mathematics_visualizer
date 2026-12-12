"""
Test fixtures and configuration for pytest.
"""

import pytest
from fastapi.testclient import TestClient

from mde.app import app
from mde.config import settings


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
