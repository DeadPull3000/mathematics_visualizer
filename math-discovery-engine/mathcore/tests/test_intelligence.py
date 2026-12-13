"""
Graph families, random samples, the conjecture oracle and the GNN playground.
"""

import networkx as nx
import pytest

from mathcore.gnn.playground import compute_gnn_comparison
from mathcore.graph.families import classify_graph
from mathcore.graph.sampling import generate_batch_data, generate_single_sample
from mathcore.oracle.laws import discover_all_laws
from mathcore.provenance import Exactness, Status


def test_graph_classifier():
    # Tree
    T = nx.path_graph(5)
    res_t = classify_graph(T).unwrap()
    assert res_t["is_tree"] is True
    assert res_t["is_bipartite"] is True
    assert res_t["family_name"] == "Tree"

    # Cycle
    C = nx.cycle_graph(6)
    res_c = classify_graph(C).unwrap()
    assert res_c["is_regular"] is True
    assert res_c["regular_degree"] == 2
    assert "Cycle" in res_c["family_name"]
    assert res_c["girth"] == 6

    # Complete graph
    K = nx.complete_graph(4)
    res_k = classify_graph(K).unwrap()
    assert res_k["is_regular"] is True
    assert "Complete" in res_k["family_name"]


def test_oracle_polynomial_and_anomalies():
    # Synthetic batch of random graphs
    batch = generate_batch_data(25, seed=3).unwrap()
    result = discover_all_laws(batch)
    assert result.provenance.exactness is Exactness.HEURISTIC
    res = result.unwrap()

    assert "conjectures" in res
    assert "linear_conjectures" in res
    assert "polynomial_conjectures" in res
    assert "anomalies" in res
    assert len(res["anomalies"]) > 0
    # Every anomaly has reason and score
    first_anom = res["anomalies"][0]
    assert "reason" in first_anom
    assert "anomaly_score" in first_anom


def test_gnn_playground():
    G = nx.cycle_graph(5)

    # GCN
    res_gcn = compute_gnn_comparison(G, "GCN").unwrap()
    assert len(res_gcn["saliency_scores"]) == 5
    assert len(res_gcn["embeddings_2d"]) == 5

    # GAT
    res_gat = compute_gnn_comparison(G, "GAT").unwrap()
    assert len(res_gat["attention_weights"]) > 0
    assert "GAT" in res_gat["model_type"]

    # GraphSAGE
    res_sage = compute_gnn_comparison(G, "GraphSAGE").unwrap()
    assert "GraphSAGE" in res_sage["model_type"]
    assert len(res_sage["saliency_scores"]) == 5


@pytest.mark.parametrize("model", ["GCN", "GAT", "GraphSAGE"])
def test_gnn_playground_is_reproducible_and_not_degenerate(model):
    G = nx.lollipop_graph(5, 3)
    runs = [compute_gnn_comparison(G, model).unwrap() for _ in range(3)]
    assert runs[0] == runs[1] == runs[2]
    assert runs[0]["saliency_status"] == "computed"
    assert max(runs[0]["saliency_scores"].values()) == 1.0
    if model == "GAT":
        weights = {round(a["weight"], 4) for a in runs[0]["attention_weights"]}
        assert len(weights) > 3, "attention must not be the uniform 1/degree it was with constant features"


def test_gnn_playground_empty_graph():
    result = compute_gnn_comparison(nx.Graph(), "GCN")
    assert result.unwrap()["saliency_status"] == "unavailable" and result.note == "The graph has no vertices."


def test_batch_sample_generation():
    sample = generate_single_sample(42).unwrap()
    assert sample["id"] == 42
    assert set(sample) == {"id", "vertices", "edges", "density", "algebraic_connectivity", "betti_0"}


def test_random_samples_are_reproducible_from_the_recorded_seed():
    first = generate_batch_data(12)
    seed = first.provenance.seed
    assert seed is not None
    assert generate_batch_data(12, seed=seed).value == first.value
    single = generate_single_sample(7)
    assert generate_single_sample(7, seed=single.provenance.seed).value == single.value


def test_classifier_reports_skipped_predicates():
    dense = nx.complete_graph(60)  # 1,770 edges: over the chordality budget
    result = classify_graph(dense)
    assert result.status is Status.PARTIAL and result.value["is_chordal"] is None
    assert "chordality" in result.note
