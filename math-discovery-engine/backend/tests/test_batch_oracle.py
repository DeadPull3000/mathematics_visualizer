"""Tests for Batch Dataset Explorer and Conjecture Oracle."""


def test_process_batch_and_oracle(client):
    # 1. Generate batch data
    batch_payload = {"num_samples": 10}
    batch_response = client.post("/api/process-batch", json=batch_payload)
    assert batch_response.status_code == 200
    batch_data = batch_response.json()["data"]
    assert len(batch_data) == 10
    assert "vertices" in batch_data[0]
    assert "edges" in batch_data[0]
    assert "betti_0" in batch_data[0]

    # 2. Feed into Conjecture Oracle
    oracle_payload = {"batch_data": batch_data}
    oracle_response = client.post("/api/process-oracle", json=oracle_payload)
    assert oracle_response.status_code == 200
    conjectures = oracle_response.json()["conjectures"]
    assert isinstance(conjectures, list)
    assert len(conjectures) > 0


def test_a_law_comes_with_its_evidence_and_a_counterexample(client):
    # Paths: E = V - 1, which a triangle or two isolated vertices refute for graphs in general.
    rows = [{"vertices": n, "edges": n - 1, "betti_0": 1} for n in range(3, 33)]
    result = client.post("/api/v1/domains/oracle", json={"batch_data": rows}).json()
    law = next(law for law in result["laws"] if law["equation"] == "V - E - 1 = 0")
    assert law["training_samples"] == 21 and law["held_out_samples"] == 9 and law["max_residual"] == 0
    assert law["graphs_tested"] == 1252
    example = law["counterexample"]["invariants"]
    assert example["vertices"] - example["edges"] != 1
    assert "[Linear] V - E - 1 = 0" in result["conjectures"]


def test_rows_that_are_not_numbers_are_the_users_error(client):
    response = client.post("/api/v1/domains/oracle", json={"batch_data": [{"vertices": "many"}] * 20})
    assert response.status_code == 400 and "vertices" in response.json()["detail"]
