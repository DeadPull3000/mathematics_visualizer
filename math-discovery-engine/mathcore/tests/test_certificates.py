"""Certificates: right on every small graph, and a checker that rejects wrong ones."""

from __future__ import annotations

from dataclasses import replace

import networkx as nx
import pytest
from hypothesis import given
from hypothesis import strategies as st

from mathcore.graph.certificates import Certificate, check, graph_certificates
from mathcore.graph.families import classify_graph
from mathcore.graph.summary import graph_summary
from mathcore.provenance import Status


def _answers(G: nx.Graph) -> dict[str, bool]:
    family, summary = classify_graph(G).unwrap(), graph_summary(G).unwrap()
    return {
        "connected": summary["is_connected"],
        "acyclic": family["is_forest"],
        "bipartite": family["is_bipartite"],
        "eulerian": family["is_eulerian"],
        "regular": family["is_regular"],
        "chordal": family["is_chordal"],
        "planar": summary["is_planar"],
    }


def _by_claim(G: nx.Graph) -> dict[str, Certificate]:
    return {c.claim: c for c in graph_certificates(G).unwrap()}


def test_every_graph_with_up_to_six_vertices():
    # graph_certificates raises if a certificate fails its check, so what is left to compare is the answers.
    for G in nx.graph_atlas_g()[1:209]:
        assert {claim: c.holds for claim, c in _by_claim(G).items()} == _answers(G)


@given(st.integers(1, 40), st.floats(0, 1), st.integers(0, 2**32))
def test_random_graphs(n, p, seed):
    G = nx.gnp_random_graph(n, p * p, seed=seed)
    assert {claim: c.holds for claim, c in _by_claim(G).items()} == _answers(G)


@pytest.mark.parametrize(
    ("graph", "claim", "kind"),
    [
        (nx.complete_graph(5), "planar", "kuratowski_subdivision"),
        (nx.petersen_graph(), "planar", "kuratowski_subdivision"),
        (nx.dodecahedral_graph(), "planar", "rotation_system"),
        (nx.cycle_graph(7), "bipartite", "odd_cycle"),
        (nx.cycle_graph(6), "chordal", "chordless_cycle"),
        (nx.path_graph(1), "eulerian", "euler_circuit"),
        (nx.star_graph(4), "regular", "unequal_degrees"),
        (nx.empty_graph(3), "connected", "separation"),
    ],
)
def test_kinds_of_witness(graph, claim, kind):
    assert _by_claim(graph)[claim].kind == kind


def test_petersen_contains_k33_but_not_k5():
    # Its vertices have degree 3, so no vertex can be a branch vertex of K5.
    assert _by_claim(nx.petersen_graph())["planar"].witness["minor"] == "K3,3"


@pytest.mark.parametrize(
    ("graph", "claim", "change"),
    [
        (nx.complete_graph(4), "connected", {"edges": [[0, 1], [1, 2], [2, 0]]}),  # a cycle misses vertex 3
        (nx.path_graph(4), "connected", {"edges": [[0, 1], [1, 2], [0, 3]]}),  # not an edge
        (nx.empty_graph(3), "connected", {"vertices": [0, 1, 2]}),  # everything is not a separation
        (nx.cycle_graph(5), "acyclic", {"cycle": [0, 1, 2]}),
        (nx.cycle_graph(5), "acyclic", {"cycle": [0, 1, 0]}),
        (nx.path_graph(4), "acyclic", {"order": [0, 1, 2]}),
        (nx.cycle_graph(4), "bipartite", {"first": [0, 1], "second": [2, 3]}),
        (nx.cycle_graph(4), "bipartite", {"first": [0, 2], "second": [1]}),
        (nx.complete_graph(5), "eulerian", {"walk": [0, 1, 2, 3, 4]}),
        (nx.star_graph(4), "regular", {"vertices": [1, 2], "degrees": [1, 1]}),
        (nx.star_graph(4), "chordal", {"order": [0, 1, 2, 3, 4]}),
        (nx.cycle_graph(6), "chordal", {"cycle": [0, 1, 2]}),
        (nx.complete_graph(5), "planar", {"minor": "K5", "branch_vertices": [0, 1, 2, 3, 4], "edges": [[0, 1]]}),
        (nx.complete_graph(4), "planar", {"clockwise_neighbours": [[0, [1, 2, 3]], [1, [0, 2, 3]], [2, [0, 1, 3]], [3, [0, 1, 2]]]}),
    ],
)
def test_the_checker_rejects_wrong_witnesses(graph, claim, change):
    good = _by_claim(graph)[claim]
    assert check(graph, good)
    assert not check(graph, replace(good, witness=change))


def test_a_certificate_does_not_fit_another_graph():
    planar = _by_claim(nx.complete_graph(5))["planar"]
    smaller = nx.complete_graph(5)
    smaller.remove_edge(0, 1)
    assert not check(smaller, planar)


def test_limits_and_the_empty_graph():
    empty = graph_certificates(nx.Graph())
    assert all(not c.holds and check(nx.Graph(), c) for c in empty.unwrap())
    dense = graph_certificates(nx.complete_graph(60))  # 1,770 edges
    assert dense.status is Status.PARTIAL and "planarity" in dense.note and "chordality" in dense.note
    assert "planar" not in {c.claim for c in dense.unwrap()}
