"""The mathematical narrator: templated commentary on computed invariants."""

from mde.services.narrator import generate_narrative


def test_mathematical_narrator():
    # Topology narrative
    sample_topology = {
        "metadata": {"num_nodes": 6, "num_edges": 7, "is_connected": True, "is_planar": True},
        "topology": {
            "betti_numbers": [1, 2, 0],
            "algebraic_connectivity": 0.85,
            "spectral_gap": 0.42,
            "cheeger_bounds": {"lower": 0.21, "upper": 0.92},
            "triangles": [[0, 1, 2]],
            "graph_family": {"family_name": "Planar Graph"},
        },
    }
    narrative = generate_narrative("topology", sample_topology)
    assert "β₀=1" in narrative.summary
    assert len(narrative.key_insights) >= 3
    assert len(narrative.theoretical_connections) >= 2
    assert len(narrative.open_questions) >= 2

    # Algebraic narrative
    sample_alg = {
        "singularities": [],
        "is_smooth": True,
        "nullstellensatz_certified": True,
    }
    alg_narrative = generate_narrative("algebraic", sample_alg, formula="x^2 + y^2 + z^2 - 1")
    assert "globally smooth" in alg_narrative.summary


def test_registry_domain_ids_reach_their_narrators(client):
    graph = client.post("/api/v1/domains/graph", json={"input_type": "formula", "raw_data": "C_6"}).json()
    by_id = client.post("/api/v1/narrate", json={"domain": "graph", "invariants": graph}).json()
    by_name = client.post("/api/v1/narrate", json={"domain": "topology", "invariants": graph}).json()
    assert by_id == by_name
    assert "domain: graph" not in by_id["summary"]  # not the generic fallback
