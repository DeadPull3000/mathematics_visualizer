"""The conjecture oracle: it finds true laws, not chance ones, and refutes those that small graphs refute."""

from __future__ import annotations

import networkx as nx
import numpy as np
import pytest

from mathcore.graph.sampling import generate_batch_data
from mathcore.oracle.laws import discover_all_laws, discover_linear_laws, discover_polynomial_laws


def _rows(graphs) -> list[dict]:
    rows = []
    for i, G in enumerate(graphs):
        spectrum = np.linalg.eigvalsh(nx.laplacian_matrix(G).toarray().astype(float))
        rows.append({
            "id": i,
            "vertices": len(G),
            "edges": G.number_of_edges(),
            "density": round(nx.density(G), 4),
            "algebraic_connectivity": round(float(spectrum[1]), 4),
            "betti_0": nx.number_connected_components(G),
        })
    return rows


def _equations(rows: list[dict]) -> set[str]:
    laws = discover_all_laws(rows).unwrap()
    return {law.equation for law in laws["linear_laws"] + laws["polynomial_laws"]}


DENSITY = "E - ρ·binom(V,2) = 0"
CONNECTED = "β₀ - 1 = 0"


@pytest.mark.parametrize(
    ("graphs", "expected"),
    [
        ([nx.random_labeled_tree(4 + i % 20, seed=i) for i in range(80)], {"V - E - 1 = 0", CONNECTED, DENSITY}),
        # lambda_2(K_n) = n; |E| = n(n - 1)/2.
        ([nx.complete_graph(3 + i) for i in range(40)], {"V - λ₂ = 0", CONNECTED, DENSITY, "V + 2 E - V² = 0"}),
        ([nx.cycle_graph(3 + i) for i in range(40)], {"V - E = 0", CONNECTED, DENSITY}),
        # The handshake lemma for cubic graphs.
        ([nx.random_regular_graph(3, 6 + 2 * (i % 10), seed=i) for i in range(60)], {"3 V - 2 E = 0", CONNECTED, DENSITY}),
    ],
    ids=["trees", "complete", "cycles", "cubic"],
)
def test_the_laws_of_a_family_and_nothing_else(graphs, expected):
    assert all(nx.is_connected(G) for G in graphs)
    assert _equations(_rows(graphs)) == expected


def test_random_graphs_satisfy_only_the_definition_of_density():
    for seed in range(12):
        assert _equations(generate_batch_data(80, seed=seed).unwrap()) == {DENSITY}


def test_laws_true_of_a_family_only_come_with_a_counterexample():
    result = discover_all_laws(_rows(nx.random_labeled_tree(4 + i % 20, seed=i) for i in range(80))).unwrap()
    laws = {law.equation: law for law in result["linear_laws"] + result["polynomial_laws"]}
    refuted = laws["V - E - 1 = 0"].counterexample
    assert len(refuted["vertices"]) - len(refuted["edges"]) != 1
    assert laws[DENSITY].counterexample is None and laws[DENSITY].graphs_tested == 1252
    assert all(law.held_out_samples == 24 and law.training_samples == 56 for law in laws.values())


def test_one_exception_among_the_samples_is_enough_to_drop_a_law():
    rows = _rows(nx.random_labeled_tree(4 + i % 20, seed=i) for i in range(80))
    for position in (0, 41, 79):  # wherever the split puts it
        broken = [dict(row) for row in rows]
        broken[position]["edges"] += 1
        assert "V - E - 1 = 0" not in _equations(broken)


def test_missing_invariants_are_left_out_rather_than_taken_as_zero():
    rows = [{"vertices": n, "edges": (n * 7) % 11} for n in range(5, 40)]
    assert discover_linear_laws(rows).unwrap() == []
    assert discover_polynomial_laws(rows).unwrap() == []


def test_values_must_be_finite_numbers():
    for bad in ("x", None, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="edges"):
            discover_linear_laws([{"vertices": 1, "edges": bad}] * 10)
