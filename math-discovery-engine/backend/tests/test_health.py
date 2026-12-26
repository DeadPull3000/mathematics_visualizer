"""Tests for health check endpoint."""

import pytest

from mde.runtime.pool import RuntimeStats


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "networkx" in data["libraries"]
    assert "numpy" in data["libraries"]


def test_liveness(client):
    assert client.get("/health/live").json() == {"status": "ok"}


@pytest.mark.parametrize(("starting", "code", "word"), [(2, 503, "starting"), (1, 200, "ready"), (0, 200, "ready")])
def test_readiness_needs_one_worker(client, monkeypatch, starting, code, word):
    class Runner:
        def stats(self):
            return RuntimeStats("processes", 2, starting, 0, 0, 32, 0, 0, 0, 0, 0, 0)

    monkeypatch.setattr("mde.routes.health.get_runner", Runner)
    response = client.get("/health/ready")
    assert (response.status_code, response.json()["status"]) == (code, word)
    assert response.json()["workers_ready"] == 2 - starting
