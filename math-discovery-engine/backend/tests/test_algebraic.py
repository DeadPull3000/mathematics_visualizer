"""Tests for Algebraic Geometry & Exact Symbolic Computation endpoint."""


def test_process_algebraic_cone(client, monkeypatch):
    # This checks what the symbolic stage finds, not its time budget: on a loaded machine the default 5 s
    # budget can run out, and the (correctly) partial result has no singularities.
    from mde.cache import math_cache
    from mde.config import settings

    monkeypatch.setattr(settings, "algebraic_solve_timeout_sec", 60.0)
    math_cache.clear()
    payload = {
        "formula": "x**2 + y**2 - z**2",
        "resolution": 15,
        "bounds": 2.0,
    }
    response = client.post("/api/process-algebraic", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["symbolic_status"] == "complete"
    assert len(data["nodes"]) > 0
    assert len(data["faces"]) > 0
    assert "jacobian" in data
    assert len(data["jacobian"]) == 3
    assert "exact_singularities" in data
    # Cone apex at origin (0, 0, 0)
    assert len(data["exact_singularities"]) > 0
    assert "grobner_basis" in data
    assert "hessian_determinant" in data
    assert len(data["grobner_basis"]) > 0
