"""REST API routes /api/frontiers/*."""


def test_frontiers_api_endpoints(client):
    """Test REST API routes for all three frontiers."""
    # 1. Ihara
    res = client.post("/api/frontiers/ihara", json={
        "raw_data": "0 1\n1 2\n2 3\n3 0\n0 2",
        "input_type": "edge_list"
    })
    assert res.status_code == 200
    data = res.json()
    assert "bass_polynomial_coeffs" in data
    assert "poles" in data

    # 2. Ricci
    res = client.post("/api/frontiers/ricci", json={
        "raw_data": "0 1\n1 2\n2 0\n2 3\n3 4\n4 5\n5 3",
        "input_type": "edge_list"
    })
    assert res.status_code == 200
    data = res.json()
    assert "average_curvature" in data
    assert len(data["edges"]) == 7

    # 3. Tropical
    res = client.post("/api/frontiers/tropical", json={
        "formula": "y**2 - x**3 - 1"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["tropical_genus"] == 1
    assert "interior_lattice_points" in data


def test_frontiers_api_rejects_graphs_over_budget(client):
    response = client.post("/api/frontiers/ihara", json={"raw_data": "C_250", "input_type": "formula"})
    assert response.status_code == 400 and "limited to 200 vertices" in response.json()["detail"]
