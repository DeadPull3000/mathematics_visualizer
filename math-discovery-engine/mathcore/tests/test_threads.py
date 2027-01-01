"""
mathcore.threads caps the BLAS and OpenMP thread pools. The default pools made
a 1,000 x 1,000 eigendecomposition about a hundred times slower on an
18-thread machine, so the API and the test suite both run with one thread.
"""

import os

import pytest

from mathcore.threads import THREAD_VARIABLES, limit_threads, thread_pools


@pytest.fixture
def restore_one_thread(monkeypatch):
    for variable in THREAD_VARIABLES:
        monkeypatch.setenv(variable, os.environ.get(variable, "1"))
    yield
    limit_threads(1)  # the session setting from conftest.py


@pytest.mark.parametrize("n", [1, 2, 3])
def test_limit_caps_every_loaded_pool_and_the_environment(restore_one_thread, n):
    limit_threads(n)
    pools = thread_pools()
    assert any(pool["api"] == "blas" for pool in pools), "NumPy's and SciPy's BLAS should be loaded"
    assert all(pool["threads"] <= n for pool in pools)
    assert all(os.environ[variable] == str(n) for variable in THREAD_VARIABLES)


@pytest.mark.parametrize("n", [0, -1])
def test_limit_rejects_fewer_than_one_thread(n):
    with pytest.raises(ValueError, match="at least 1"):
        limit_threads(n)


def test_thread_pools_describe_each_pool():
    for pool in thread_pools():
        assert set(pool) == {"api", "library", "version", "threads"}
        assert pool["api"] in {"blas", "openmp"}
        assert isinstance(pool["threads"], int) and pool["threads"] >= 1


def test_the_test_session_runs_with_one_thread():
    assert all(pool["threads"] == 1 for pool in thread_pools())
